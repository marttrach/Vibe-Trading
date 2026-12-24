"""Check the key-gated data sources with the container's own environment.

    docker compose exec -T vibe-trading python - < scripts/pve-check-data-keys.py

Requests the same endpoints the app calls (agent/backtest/loaders/*_loader.py,
agent/src/tools/fred_macro_tool.py) and prints one line per source. Keys are
never printed. Exits 1 when a configured key does not return data.
"""

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, time, timedelta, timezone

END = date.today() - timedelta(days=1)
START = END - timedelta(days=14)


def _epoch(day: date) -> int:
    return int(datetime.combine(day, time(), timezone.utc).timestamp())


# (label, env var, query parameter carrying the key, url, other parameters)
CHECKS = [
    ("FRED     get_macro_series", "FRED_API_KEY", "api_key",
     "https://api.stlouisfed.org/fred/series/observations",
     {"series_id": "DGS10", "file_type": "json", "observation_start": START.isoformat()}),
    ("Finnhub  key validity (quote)", "FINNHUB_API_KEY", "token",
     "https://finnhub.io/api/v1/quote", {"symbol": "AAPL"}),
    ("Finnhub  OHLCV source (stock/candle)", "FINNHUB_API_KEY", "token",
     "https://finnhub.io/api/v1/stock/candle",
     {"symbol": "AAPL", "resolution": "D", "from": _epoch(START), "to": _epoch(END)}),
    ("Tiingo   OHLCV source", "TIINGO_API_KEY", "token",
     "https://api.tiingo.com/tiingo/daily/AAPL/prices",
     {"startDate": START.isoformat(), "endDate": END.isoformat()}),
    ("FMP      OHLCV source (/stable/)", "FMP_API_KEY", "apikey",
     "https://financialmodelingprep.com/stable/historical-price-eod/full",
     {"symbol": "AAPL", "from": START.isoformat(), "to": END.isoformat()}),
]


def rows(payload: object) -> int:
    """Count usable data rows in a provider payload; 0 means nothing usable."""
    if isinstance(payload, list):
        return len(payload)
    if not isinstance(payload, dict) or "error" in payload or "Error Message" in payload:
        return 0
    if "observations" in payload:  # FRED
        return len(payload["observations"])
    if "historical" in payload:  # FMP legacy shape
        return len(payload["historical"])
    if "s" in payload:  # Finnhub candle: "ok" or "no_data"
        return len(payload.get("t") or []) if payload["s"] == "ok" else 0
    return 1 if payload.get("c") else 0  # Finnhub quote: current price


assert rows([{"date": "2026-01-02"}]) == 1 and rows([]) == 0
assert rows({"observations": [{}, {}]}) == 2 and rows({"historical": [{}]}) == 1
assert rows({"s": "ok", "t": [1, 2, 3]}) == 3 and rows({"s": "no_data"}) == 0
assert rows({"c": 190.5}) == 1 and rows({"c": 0}) == 0
assert rows({"error": "no access"}) == 0 and rows({"Error Message": "x"}) == 0 and rows("x") == 0


def check(env: str, key_param: str, url: str, params: dict) -> tuple[bool | None, str]:
    """Return (ok, detail); ok is None when the key is not configured."""
    key = os.environ.get(env, "").strip()
    if not key:
        return None, f"{env} is not in the container environment"
    request = urllib.request.Request(
        f"{url}?{urllib.parse.urlencode({**params, key_param: key})}",
        headers={"User-Agent": "vibe-trading-key-check"},
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            status, body = response.status, response.read(1 << 20)
    except urllib.error.HTTPError as exc:
        status, body = exc.code, exc.read(1 << 20)
    except OSError as exc:
        return False, f"network error: {str(exc).replace(key, '***')}"
    text = body.decode("utf-8", "replace").replace(key, "***")
    try:
        count = rows(json.loads(text))
    except ValueError:
        count = 0
    if status == 200 and count:
        return True, f"HTTP 200, {count} row(s)"
    return False, f"HTTP {status}: {' '.join(text.split())[:160]}"


def main() -> int:
    failed = False
    for label, env, key_param, url, params in CHECKS:
        ok, detail = check(env, key_param, url, params)
        failed |= ok is False
        verdict = {True: "OK  ", False: "FAIL", None: "SKIP"}[ok]
        print(f"{verdict} | {label:<37} | {detail}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
