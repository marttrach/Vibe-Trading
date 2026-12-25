"""Regenerate the Traditional Chinese (Taiwan) UI locale from zh-CN.json.

    uv run --no-project --with opencc-python-reimplemented scripts/pve-make-zh-tw.py

Run it after merging upstream when zh-CN.json gained keys; until then the UI
shows English for the keys zh-TW.json lacks.
"""

import json
import re
from pathlib import Path

from opencc import OpenCC

LOCALES = Path(__file__).resolve().parent.parent / "frontend/src/i18n/locales"
# Taiwan wording OpenCC's phrase table does not cover.
# ponytail: plain substring replacement; give a term more context here if it
# ever rewrites the wrong word.
TERMS = {
    "市盈率": "本益比", "市淨率": "股價淨值比", "止損": "停損", "止盈": "停利", "期權": "選擇權",
    "倉位": "部位", "持倉": "部位", "做空": "放空", "股息": "股利", "換手率": "週轉率",
    "收益率": "報酬率", "牛市": "多頭市場", "熊市": "空頭市場", "衍生品": "衍生性商品",
    "宏觀經濟": "總體經濟", "質量": "品質", "響應": "回應", "實時": "即時", "只讀": "唯讀",
    "賬": "帳", "臺": "台",
}
_cc = OpenCC("s2twp")
_term = re.compile("|".join(sorted(map(re.escape, TERMS), key=len, reverse=True)))
# OpenCC turns every 通过 into 透過 ("by way of"); where it meant "passed", put 通過 back.
_PASSED = re.compile(r"(?<=[試查證驗])透過|(?<=送達)透過|透過(?=驗證|校驗|[的後。：；，」）]|$)")


def _fix(text: str) -> str:
    return _PASSED.sub("通過", _term.sub(lambda m: TERMS[m[0]], _cc.convert(text)))


def convert(node):
    """Convert every string value; keys, {{placeholders}} and <tags> stay untouched."""
    if isinstance(node, dict):
        return {key: convert(value) for key, value in node.items()}
    if isinstance(node, list):
        return [convert(value) for value in node]
    if not isinstance(node, str):
        return node
    parts = re.split(r"(\{\{.*?\}\}|<[^>]+>)", node)
    return "".join(part if i % 2 else _fix(part) for i, part in enumerate(parts))


assert convert({"k": "回测{{name}}的<b>期权</b>"}) == {"k": "回測{{name}}的<b>選擇權</b>"}
assert _fix("测试通过，已通过另一条连接下载") == "測試通過，已透過另一條連線下載"

source = json.loads((LOCALES / "zh-CN.json").read_text(encoding="utf-8"))
(LOCALES / "zh-TW.json").write_text(
    json.dumps(convert(source), ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
)
