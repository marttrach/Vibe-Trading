# PVE 自託管 Fork（`pve-selfhost` 分支）

[HKUDS/Vibe-Trading](https://github.com/HKUDS/Vibe-Trading) 的個人部署分支：跑在 Proxmox VE 的 Debian VM 上，區網存取，LLM 用 Anthropic，台股資料走 FinMind MCP。

- `main`：只鏡像 `upstream/main`，不放任何客製化。
- `pve-selfhost`：`main` 加上下表這些改動，VM 上跑的就是這個分支。

| 檔案 | 用途 |
| :--- | :--- |
| `Dockerfile`（`USER vibe` 前的一個區塊） | 裝 `langchain-anthropic`（受 lock 版本約束）、獨立的 `/opt/finmind-venv`（`finmind-mcp`），並在 build 階段驗證兩者可 import |
| `requirements-finmind-lock.txt` | `/opt/finmind-venv` 的雜湊鎖定清單；升級 `finmind-mcp` 的指令在檔頭 |
| `.github/workflows/pve-selfhost-build.yml` | push 到 `pve-selfhost` 時在 GitHub Actions 建置映像並測 FinMind 握手（fork 要先到 Actions 分頁啟用） |
| `docker-compose.override.example.yml` | 把 8899 開到區網，不必改官方 `docker-compose.yml` |
| `agent.json.example` | FinMind MCP client 設定範本 |
| `scripts/pve-update.sh` | 更新腳本：合併 upstream → 重建 → 重啟 |
| `scripts/pve-check-data-keys.py` | 在容器內直連 FRED / Finnhub / Tiingo / FMP 驗證金鑰 |
| `.gitignore`（一行） | 忽略 `docker-compose.override.yml` |
| `frontend/src/i18n/locales/zh-TW.json`、`scripts/pve-make-zh-tw.py` | Web UI 的繁體中文（語言選單的「繁體中文」）。由 `zh-CN.json` 以 OpenCC 加台灣用語表轉出；upstream 新增字串後重跑腳本（指令在檔頭），沒重跑的字串先顯示英文 |
| `frontend/src/i18n/index.ts`、`agent/src/notifications/{policy,templates}.py`（各一兩行） | 註冊 `zh-TW` 語系與通知文字 |

`fastmcp` 不需要另外裝：官方 lock 檔已含 `fastmcp`（client + server）。`finmind-mcp` 需要 `mcp>=2`、`fastmcp` 需要 `mcp<2`，兩者不能共用 `/opt/venv`，所以 FinMind 一定要留在獨立 venv。

## 部署

需要 Docker Compose ≥ 2.24.4（`!override` 標籤；用 `docker compose version` 確認）。

**從舊的熱修補工作目錄遷移**（VM 上執行一次）：

```bash
cd ~/Vibe-Trading
git status --short                                # 預期只有 docker-compose.yml、Dockerfile 兩個 M
git diff > ~/vibe-trading-hotpatch.diff            # 保險：備份舊的熱修補
git checkout -- docker-compose.yml Dockerfile     # 工作目錄回到乾淨
git remote rename origin upstream                 # 官方 repo 改名為 upstream
git remote add origin https://github.com/<你的帳號>/Vibe-Trading.git
git fetch origin
git switch -c pve-selfhost origin/pve-selfhost

cp docker-compose.override.example.yml docker-compose.override.yml
docker compose config | grep -E 'host_ip|published'   # 只能有一組：0.0.0.0 / 8899
# 埠設定不對就不啟動：否則舊容器會被換成起不來（重複發布）或只綁 127.0.0.1 的新容器
if [ "$(docker compose config | grep -cE 'host_ip: 0\.0\.0\.0|published:')" = 2 ]; then
  scripts/pve-update.sh        # 併入最新 upstream → 重建 → 重啟；之後的日常更新也是它
else
  echo '埠設定不對：確認 docker-compose.override.yml 存在，且 Docker Compose >= 2.24.4' >&2
fi
ln -sf "$PWD/scripts/pve-update.sh" ~/update_vibe_trading.sh   # 取代舊的 sed 腳本
```

**全新部署**：`git clone -b pve-selfhost <你的 fork>`、`git remote add upstream https://github.com/HKUDS/Vibe-Trading.git`、`cp agent/.env.example agent/.env` 填好金鑰（**一定要設 `API_AUTH_KEY`**），再從上面的 `cp docker-compose.override...` 往下做。

**FinMind MCP**（volume 在第一次 `up` 之後才存在；已經有 `agent.json` 的機器不會被覆蓋，可整段略過）：

```bash
VOL=/var/lib/docker/volumes/vibe-trading_vibe-home/_data
[ -e "$VOL/agent.json" ] || install -o 1000 -g 1000 -m 600 agent.json.example "$VOL/agent.json"
nano "$VOL/agent.json"                       # 填入 FINMIND_TOKEN
chown 1000:1000 "$VOL/agent.json"
docker compose restart vibe-trading          # agent.json 不支援熱重載
```

`readonlyTools: ["*"]` 不能拿掉：FinMind 的工具都沒有宣告 `readOnlyHint`，沒有這行會被當成寫入型工具（不重試、子代理與排程 worker 不能用）。

## 規則

**檔案擁有者**：容器以 `vibe`（UID/GID `1000`）執行。在 Host 用 `root` 建立或改過 `vibe-home/_data/` 內的任何檔案（新建的檔案屬於 `root`，`sed -i` 則會把既有檔案換成 `root` 擁有的新檔），事後一律 `chown 1000:1000 <檔案>`，否則容器內 `PermissionError`。

**改了什麼、要做什麼**：

| 改動 | 生效方式 |
| :--- | :--- |
| `agent/.env` | `docker compose up -d --force-recreate`（`restart` **不會**重讀 `env_file`） |
| `docker-compose.override.yml` | `docker compose up -d` |
| `vibe-home/_data/agent.json` | `chown 1000:1000` 後 `docker compose restart vibe-trading` |
| Web UI 設定頁 | 立即生效，並寫入 `vibe-home/_data/.env` |
| `Dockerfile`、程式碼、更新 upstream | `docker compose up -d --build`（或直接跑更新腳本） |

**兩個 `.env` 的優先順序**（依 `agent/src/providers/settings.py`）：

- `agent/.env` 在容器**建立時**被 Compose 注入成環境變數；容器啟動時這些值優先。
- `vibe-home/_data/.env` 是 Web UI 的存檔：儲存當下立刻套用到執行中的行程；重啟後只補上環境變數裡**沒有**的鍵。第一次從 Web UI 儲存時，還會把當時 `agent/.env` 的內容整份複製進去。
- 所以：同一個鍵只放一邊。模型不如預期時兩個檔都看，並確認上次改 `agent/.env` 後是 `--force-recreate` 而不是 `restart`；舊對話會沿用自己的模型，測試請開新對話。

**Claude 5.x 模型**：`LANGCHAIN_TEMPERATURE` 要是 `1`（fork 已把預設值改成 `1`；`agent/.env` 或 Web UI 若另外寫了別的值仍以寫的為準），或設定 `LANGCHAIN_REASONING_EFFORT`，否則會報 `temperature is not supported for <model> at non-default values`。

**容器是唯讀的**（`read_only: true`，`~/.cache` 是 tmpfs）：執行期不能 `pip install` / `uvx`，要裝的東西一律加進 `Dockerfile` 的 fork 區塊再 `--build`。

## 安全

- 8899 開到區網後，`API_AUTH_KEY` 是唯一的門。override 範例同時把 `VIBE_TRADING_TRUST_DOCKER_LOOPBACK` 關掉，萬一金鑰沒設，結果是全部 403 而不是免驗證。
- `API_AUTH_KEY` 用亂數產生：`openssl rand -hex 32`。
- 8899 是明文 HTTP，金鑰在區網上可被側錄。只在信任的區網使用；要從外面連就走 VPN（WireGuard / Tailscale）或前面架 TLS 反向代理，不要直接做 port forwarding。
- Docker 發布的埠會繞過 VM 內的 `ufw`／`iptables INPUT` 規則。要限制誰能連，用 PVE 防火牆（VM 網卡層級）只放行自己的裝置，或把 override 的 `0.0.0.0` 改成 VM 的區網 IP。
- MCP server 子行程會繼承容器的**全部**環境變數（包含 `ANTHROPIC_API_KEY` 等），只掛你信任的 MCP server。所以 `finmind-mcp` 與它的相依套件用 `requirements-finmind-lock.txt` 鎖定版本與雜湊，重建時不會自動換成新版。
- 不可進 Git：`agent/.env`、`docker-compose.override.yml`、含真實 token 的 `agent.json`、Docker volume 內的任何檔案。前三者已被 `.gitignore` 擋下；push 前仍先看 `git status`。

## 更新

```bash
~/update_vibe_trading.sh      # = scripts/pve-update.sh
```

依序 `git fetch` → 合併 `origin/pve-selfhost`（從別台機器推上 fork 的改動）→ 合併 `upstream/main` → `docker compose up -d --build`。合併衝突時腳本在重建之前就停下，執行中的容器不受影響：解完衝突 `git commit`，或 `git merge --abort`，再重跑。`Dockerfile` 的 fork 改動只有 `USER vibe` 前那一個區塊，衝突時保留該區塊即可。

讓 fork 的 `main` 跟上官方（在有 push 權限的機器上，或用 GitHub 的 *Sync fork*）：

```bash
git fetch upstream && git push origin upstream/main:main
```

舊映像會累積，偶爾清一次：`docker image prune -f`。

## 診斷

```bash
VOL=/var/lib/docker/volumes/vibe-trading_vibe-home/_data

# Web UI 顯示「0s 失敗」時先看這個：真正的錯誤在 attempt.json，不在 SSE 事件裡
cat "$(ls -t $VOL/sessions/*/attempts/*/attempt.json | head -n 1)"

# 實際生效的 provider / model
curl -s -H "Authorization: Bearer $(docker compose exec -T vibe-trading printenv API_AUTH_KEY)" \
  http://127.0.0.1:8899/api/system/llm-readiness; echo

# 容器日誌（濾掉一般 HTTP log）；FinMind 掛掉會出現 "Skipped MCP server 'finmind'"
docker compose logs --tail 80 vibe-trading 2>&1 | grep -vE "INFO:.*HTTP/1\.1"

# 實際發布的埠：應為 0.0.0.0:8899
docker compose port vibe-trading 8899

# FinMind MCP 握手：應回一行含 "serverInfo":{"name":"finmind"...} 的 JSON
docker compose exec -T vibe-trading sh -c 'printf "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"initialize\",\"params\":{\"protocolVersion\":\"2024-11-05\",\"capabilities\":{},\"clientInfo\":{\"name\":\"test\",\"version\":\"1.0\"}}}\n" | timeout 5 /opt/finmind-venv/bin/finmind-mcp'

# FinMind 端對端：Web UI 開新對話問「用 FinMind 查 2330 近五日三大法人買賣超、融資融券餘額與最近一期月營收」，
# 再數最新對話裡的 mcp_finmind_* 工具呼叫（> 0 才算真的走 FinMind）
grep -c 'mcp_finmind_' "$(ls -t $VOL/sessions/*/thread.jsonl | head -n 1)"

# FRED / Finnhub / Tiingo / FMP 第一步：用容器內的金鑰直連程式實際呼叫的端點
docker compose exec -T vibe-trading python - < scripts/pve-check-data-keys.py

# 第二步：確認 App 真的用到這些金鑰，而不是悄悄降級到免費來源。Web UI 開新對話貼上：
#   用 get_market_data 取 AAPL.US 最近 5 個交易日的日 K，分三次呼叫，source 依序指定 tiingo、fmp、finnhub，
#   不要改用其他來源；再用 get_macro_series 取 DGS10 最近 5 筆。
# 再稽核最新對話。requested_source 為 tiingo / fmp / finnhub 的各要有一列，且 source 與它相同、fallback_used 為 false
# （金鑰沒生效時 tiingo / finnhub 會變成 source yahoo、fallback_used true；fmp 不降級，會直接沒有那一列）：
T="$(ls -t $VOL/sessions/*/thread.jsonl | head -n 1)"
grep -oE 'source[^a-z]+[a-z0-9_]+[^a-z]+requested_source[^a-z]+[a-z0-9_]+[^}]*fallback_used[^a-z]+[a-z]+' "$T" | sort | uniq -c
grep -cE 'source[^a-z]+fred[^a-z]+data[^a-z]+series_id' "$T"    # FRED：> 0 才算成功
```

- FinMind 工具回傳「401 Unauthorized（Token 無效）」：`agent.json` 的 `FINMIND_TOKEN` 有誤，改完 `chown` 並重啟。
- FinMind 下載工具或回測快取出現 `PermissionError`：`cache/` 被 `root` 建立過。下載目錄不必手動建（`finmind-mcp` 會自己建）；整日資料寫在 `cache/finmind/`，財報檔寫在**上一層**的 `cache/financial_report_file/`，Vibe-Trading 自己的快取也在 `cache/` 下，所以整個目錄都要屬於 `1000`：`chown -R 1000:1000 "$VOL/cache"`。
- 金鑰檢查中 `Finnhub key validity` 為 OK 但 `stock/candle` 為 FAIL 403：金鑰有效，只是該方案沒有日 K 端點，Vibe-Trading 的 `finnhub` 行情來源無法使用，其餘來源不受影響。
- FMP 已使用 `/stable/` 端點（`agent/backtest/loaders/fmp_loader.py`），不需要調整。Finnhub / Tiingo / FMP 在 Vibe-Trading 內只作為美股日 K 的備援來源，FRED 供 `get_macro_series` 使用。
- `/brokers` 一整排 `alive: false` 是沒綁實盤券商時的正常狀態。
