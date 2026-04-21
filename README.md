# Binance 網格交易機器人 + Dashboard

支援 Binance **現貨(Spot)** 與 **U 本位合約(USDT-M Futures)** 的進階網格策略,
同時可執行多個策略實例,內建模擬 / 實盤切換(Paper / Live),
附帶 React Dashboard 即時監控。

> ⚠ 本專案僅供研究與學習使用。實盤交易涉及高風險,作者對使用後果不負責。

**操作步驟與 Cursor 設定**請見 [docs/操作教學.md](docs/操作教學.md)。

## 特色

- **多策略並行**:每個策略獨立 asyncio task,彼此互不影響
- **進階網格**:等差 / 等比 / 無限網格、動態上下界平移、跟隨止損止盈、Spot 單邊 / Futures 雙向
- **模擬 / 實盤可切換**:策略層級欄位,同一套代碼跑 Paper 驗證、跑 Live 實戰
- **統一介面**:基於 ccxt 封裝,可輕鬆擴充其他交易所
- **即時 Dashboard**:React + TailwindCSS,透過 WebSocket 推播策略狀態、成交、日誌
- **風控**:全域 Kill Switch、日虧損上限、每策略資金上限
- **Docker 化**:一鍵部署到本地 / VPS / AWS / GCP

## 技術堆疊

| 層 | 技術 |
| --- | --- |
| 後端 | Python 3.11 · FastAPI · asyncio · SQLAlchemy 2.0 · ccxt · loguru |
| 資料庫 | PostgreSQL(或 SQLite 做本地測試) |
| 前端 | React 18 · TypeScript · Vite · TailwindCSS · TanStack Query · Lightweight-Charts |
| 部署 | Docker · docker-compose · nginx |

## 專案結構

```
trading-bot/
├── trading-bot-backend/     # Python backend (FastAPI)
│   ├── app/
│   │   ├── exchanges/       # ExchangeClient 抽象 + Spot/Futures/Paper
│   │   ├── strategies/      # 進階網格 + Runner + Manager
│   │   ├── execution/       # 一次性 order routing
│   │   ├── risk/            # Kill switch + 日虧損風控
│   │   ├── api/             # REST routes + WebSocket hub
│   │   ├── services/        # 共享 market data hub
│   │   └── models/          # SQLAlchemy ORM
│   ├── alembic/             # 資料庫 migrations
│   └── Dockerfile
├── trading-bot-frontend/    # React Dashboard
│   ├── src/pages/           # Overview / Strategies / NewStrategy / Detail / Settings
│   ├── src/components/      # Layout / StrategyCard / GridChart / KillSwitch ...
│   └── Dockerfile
└── docker-compose.yml
```

## 快速啟動

### 用 Docker(推薦)

```bash
cp .env.example .env
# 編輯 .env:如需跑實盤,填入 BINANCE_API_KEY / SECRET
docker compose up -d --build
```

- Dashboard: <http://localhost:8080>
- API: <http://localhost:8000/api/health>

> 即使沒填 API Key,仍可使用 Paper 模擬盤(行情免費讀取)。

### 本地開發(不用 Docker)

**後端**

```bash
cd trading-bot-backend
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env

# 初始化資料庫(本地預設使用 SQLite)
alembic upgrade head

uvicorn app.main:app --reload
# 或:python -m uvicorn app.main:app --reload
```

**前端**

```bash
cd trading-bot-frontend
npm install
npm run dev
```

前端會跑在 <http://localhost:5173>,透過 Vite proxy 把 `/api/*` 轉到後端。

## 使用流程

1. 打開 Dashboard → 點「建立策略」
2. 選擇市場(現貨 / 合約)、交易對、網格參數
3. **選擇交易模式**:
   - **Paper(模擬)**:用真實行情 + 虛擬餘額,不下真單
   - **Live(實盤)**:實際透過 API 下單。UI 會要求再次輸入交易對以確認
4. 送出後在「策略列表」點「啟動」
5. 「策略詳情頁」可以即時看到:
   - 價格走勢 + 網格線(水平點線)+ 成交標記(上下箭頭)
   - 當前掛單、成交歷史
   - 即時日誌(WebSocket 推播)

## 安全須知

- 建議只開 Binance API 的「現貨交易」+「合約交易」權限,**不要** 開提幣
- `.env` 絕對不要提交到 git(已在 `.gitignore`)
- 本機使用時可綁定 IP;VPS 上跑請在 Binance 後台加上 IP 白名單
- 隨時可以從頁首的 **Kill Switch** 一鍵暫停所有策略

## 雲端部署建議

### AWS(ECS Fargate 或 EC2 + docker-compose)

1. 建立一台 t3.small 或以上的 EC2,安裝 Docker + docker compose plugin
2. `git clone` 本專案 → 複製 `.env`
3. 建議把 PostgreSQL 換成 RDS(修改 `docker-compose.yml` 的 `DATABASE_URL`)
4. 在 Security Group 只開放 443(或你反代的 port)
5. 用 Caddy / Cloudflare Tunnel 反代到 `frontend:80`

### GCP(Cloud Run + Cloud SQL)

1. 把 backend 打成 image 推到 Artifact Registry
2. Cloud Run 部署 backend,環境變數指向 Cloud SQL(Unix socket 或 private IP)
3. Frontend 同樣部署 Cloud Run 或 Firebase Hosting
4. 用 Secret Manager 存 `BINANCE_API_KEY` 並注入

### 長時間運行的注意事項

- 目前市場資料用輪詢(REST `fetch_ticker`),高頻策略請改用 WebSocket(TODO)
- 目前 live 模式的成交偵測靠輪詢 `fetch_order`,建議改用 Binance 的 user-data stream(TODO)
- Docker compose 已開啟 `restart: unless-stopped`,容器會自動重啟

## 網格策略參數一覽

| 參數 | 說明 |
| --- | --- |
| `lower_price / upper_price` | 網格上下界 |
| `grid_count` | 網格數量(2~500) |
| `grid_type` | `arithmetic`(等差)/ `geometric`(等比) |
| `infinite` | 價格穿越邊界時自動延展 |
| `quote_per_grid` | 每格下單金額(USDT) |
| `direction` | `long` / `short` / `both`(合約) |
| `leverage` | 合約槓桿(1~125) |
| `auto_shift` | 價格突破 `shift_trigger_pct * 區間` 時整條平移 |
| `trailing_stop_pct` | 權益下跌此百分比即清倉 |
| `take_profit_pct` | 權益上漲此百分比即清倉 |
| `stop_loss_price / take_profit_price` | 硬性價格觸發清倉 |

## Roadmap

- [ ] WebSocket 行情直連(降低延遲 + 免 API rate-limit)
- [ ] User data stream 實時成交回報
- [ ] 回測模組(用歷史 K 線重放)
- [ ] AI 參數推薦(根據波動率、趨勢自動給建議)
- [ ] 多帳戶支援
- [ ] Prometheus / Grafana 監控

## License

MIT
