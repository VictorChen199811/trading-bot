# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

### Backend (Python 3.11 + FastAPI)

```bash
cd trading-bot-backend
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Database migrations
alembic upgrade head

# Run dev server (port 8000)
uvicorn app.main:app --reload

# Lint
ruff check .
ruff format .

# Tests (asyncio_mode = "auto" configured in pyproject.toml)
pytest
pytest tests/test_grid_logic.py          # single file
pytest tests/test_grid_logic.py::test_fn  # single test
```

### Frontend (React 18 + TypeScript + Vite)

```bash
cd trading-bot-frontend
npm install

# Dev server (port 5173, proxies /api/* → localhost:8000)
npm run dev

# Type-check (no separate lint script; tsc --noEmit is the lint command)
npm run lint

# Production build
npm run build
```

### Docker (full stack)

```bash
cp .env.example .env   # fill BINANCE_API_KEY/SECRET for live mode
docker compose up -d --build

# Dashboard: http://localhost:8080
# API:       http://localhost:8000/api/health
```

Without API keys the system runs in Paper (simulated) mode.

---

## Architecture

### Data Flow

```
Binance REST/WS
    ↓
ExchangeClient (spot / futures / paper)
    ↓
StrategyRunner  ←→  MarketHub (broadcast price ticks)
    ↓
AdvancedGridStrategy (pure logic, no I/O)
    ↓
SQLAlchemy ORM  →  PostgreSQL / SQLite
    ↓
FastAPI REST + WebSocketHub
    ↓
React Dashboard (TanStack Query + Zustand + WebSocket hook)
```

### Backend (`trading-bot-backend/app/`)

**Strategy engine** is split into three layers:

| File | Role |
|------|------|
| `strategies/grid_advanced.py` | Pure grid logic: level generation (arithmetic / geometric / infinite), counter-order routing, auto-shift, trailing stop. No I/O. |
| `strategies/runner.py` | `StrategyRunner` — one asyncio Task per strategy. Subscribes to `MarketHub`, calls the pure logic, executes orders via `ExchangeClient`, persists fills to DB, broadcasts via `WebSocketHub`. |
| `strategies/manager.py` | `StrategyManager` — lifecycle registry for all runners; restores running strategies on startup. |

**Exchange abstraction** (`exchanges/`): `ExchangeClient` abstract base; concrete implementations are `BinanceSpotClient`, `BinanceFuturesClient`, `PaperExchange`. `factory.py` selects the correct one based on `market` + `mode` fields. Adding a new exchange means implementing `ExchangeClient`.

**Shared services:**
- `services/market_data.py` — `MarketHub` singleton: polls exchange for price ticks and fan-outs to all subscribed strategy queues. Strategies never call the exchange for price directly.
- `risk/manager.py` — `RiskManager`: enforces global kill switch, daily loss cap, max concurrent strategies.
- `api/ws_hub.py` — `WebSocketHub`: broadcasts fills, logs, and state changes to all connected frontend clients.

**Startup sequence** (`main.py` lifespan): `init_db` → `risk.start` → `load_cryptopulse_state` → `manager.restore_running` → `start_cryptopulse`.

**CryptoPulse** (`cryptopulse/`) is a separate, optional AI agent for perpetual futures trend trading (EMA 20/50 golden cross + RSI). It runs alongside the grid strategies and has its own state, executor, and Telegram logger. Controlled via `/api/cryptopulse/*` endpoints.

**Database:** SQLAlchemy 2.0 async ORM. Local dev defaults to SQLite (`trading_bot.db`); Docker uses PostgreSQL. Schema is managed via Alembic (`alembic/`). Key models: `Strategy`, `GridLevel`, `Order`, `Fill`, `PnLSnapshot`, `StrategyLog`.

**Config** (`config.py`): `pydantic-settings` reads from `.env`. All settings accessed via `settings` singleton.

### Frontend (`trading-bot-frontend/src/`)

- **`lib/api.ts`** — typed fetch wrappers for all REST calls.
- **`lib/ws.ts`** / **`hooks/useWebSocket.ts`** — WebSocket client; components subscribe to real-time events (fills, logs, price ticks).
- **`store/index.ts`** — Zustand store for lightweight UI state.
- TanStack Query handles server-state caching and refetch; Zustand handles ephemeral UI state.
- `GridChart.tsx` wraps `lightweight-charts` to render price + grid levels + fill markers.

### Key Design Decisions

- **`AdvancedGridStrategy` is pure**: it takes price + current state and returns actions. Side effects (orders, DB writes) are all in `StrategyRunner`. This makes the logic unit-testable without mocks.
- **`MarketHub` decouples strategies from the exchange**: strategies receive price ticks via an `asyncio.Queue`, not direct API calls. Rate-limit concerns are isolated to `MarketHub`.
- **Paper mode is transparent**: `PaperExchange` implements the same `ExchangeClient` interface and simulates fills in-process. Strategy code is unaware of the mode.
- **Current limitation**: market data uses REST polling (`fetch_ticker`). WebSocket streaming is a known TODO for lower latency.
