export type Market = "spot" | "futures";
export type Mode = "paper" | "live";
export type Side = "buy" | "sell";
export type GridType = "arithmetic" | "geometric";
export type Direction = "long" | "short" | "both";
export type StrategyStatus =
  | "pending"
  | "running"
  | "paused"
  | "stopped"
  | "error";

export interface GridParams {
  lower_price: number;
  upper_price: number;
  grid_count: number;
  grid_type: GridType;
  infinite: boolean;
  quote_per_grid: number;
  leverage: number;
  direction: Direction;
  trailing_stop_pct?: number | null;
  take_profit_pct?: number | null;
  stop_loss_price?: number | null;
  take_profit_price?: number | null;
  auto_shift: boolean;
  shift_trigger_pct: number;
  initial_balance?: number | null;
}

export interface Strategy {
  id: number;
  name: string;
  symbol: string;
  market: Market;
  mode: Mode;
  status: StrategyStatus;
  params: Partial<GridParams> & Record<string, unknown>;
  virtual_balance: number;
  base_balance: number;
  realized_pnl: number;
  unrealized_pnl: number;
  last_price: number;
  fills_count: number;
  last_error: string | null;
  created_at: string | null;
  started_at: string | null;
  stopped_at: string | null;
}

export interface Order {
  id: number;
  strategy_id: number;
  exchange_order_id: string | null;
  symbol: string;
  side: Side;
  type: "limit" | "market";
  price: number;
  quantity: number;
  filled: number;
  mode: Mode;
  status: string;
  created_at: string | null;
}

export interface Fill {
  id: number;
  strategy_id: number;
  order_id: number | null;
  symbol: string;
  side: Side;
  price: number;
  quantity: number;
  fee: number;
  realized_pnl: number;
  mode: Mode;
  created_at: string | null;
}

export interface PnLPoint {
  id: number;
  strategy_id: number;
  realized_pnl: number;
  unrealized_pnl: number;
  equity: number;
  price: number;
  created_at: string | null;
}

export interface LogEntry {
  id: number;
  strategy_id: number | null;
  level: string;
  message: string;
  created_at: string | null;
}

export interface GridLevel {
  id: number;
  strategy_id: number;
  price: number;
  side: Side;
  size: number;
  state: "open" | "filled" | "cancelled";
  exchange_order_id: string | null;
  created_at: string | null;
  filled_at: string | null;
}

export interface SystemStatus {
  kill_switch: boolean;
  running_strategies: number;
  total_strategies: number;
  live_credentials_configured: boolean;
  binance_env: string;
}

export interface CryptoPulseStatus {
  enabled: boolean;
  dry_run: boolean;
  paused: boolean;
  task_running: boolean;
  symbol: string;
  margin_usdt: number;
  leverage: number;
  stop_pct: number;
  take_pct: number;
  poll_sec: number;
  /** 上次掃描時間（ISO 8601），尚未掃描時為 null */
  last_polled_at: string | null;
  pnl_log_path: string;
  /** 資料表 cryptopulse_settings 最後寫入時間（ISO 8601） */
  state_updated_at: string | null;
  state_table: string;
  telegram_configured: boolean;
  binance_env: string;
  live_credentials_configured: boolean;
}

/** GET /cryptopulse/logs — 結構化事件紀錄 */
export interface CryptoPulseLogEntry {
  id: number;
  created_at: string | null;
  event_type: "info" | "signal" | "trade" | "error";
  symbol: string | null;
  dry_run: boolean | null;
  // signal
  signal_detected: boolean | null;
  reason: string | null;
  close_price: number | null;
  ema20: number | null;
  ema50: number | null;
  rsi14: number | null;
  // trade
  trade_ok: boolean | null;
  avg_entry: number | null;
  amount: number | null;
  bumped_min_notional: boolean | null;
  message: string;
}

export interface WsMessage {
  event: string;
  payload: Record<string, unknown>;
}

/** POST /strategies/:id/backtest 回傳結構 */
export interface BacktestRunMetrics {
  bars: number;
  fills: number;
  initial_equity: number;
  final_equity: number;
  realized_pnl: number;
  unrealized_pnl_end: number;
  total_return_pct: number;
  max_drawdown_pct: number;
  stopped_reason: string | null;
}

export interface BacktestOutOfSample {
  split_bar_index: number;
  train_bars: number;
  test_bars: number;
  in_sample: BacktestRunMetrics;
  out_of_sample_run: BacktestRunMetrics;
}

export interface BacktestMonteCarlo {
  runs: number;
  block_size: number;
  total_return_pct_mean: number;
  total_return_pct_std: number;
  total_return_pct_p5: number;
  total_return_pct_p50: number;
  total_return_pct_p95: number;
}

export interface BacktestMeta {
  strategy_id: number;
  symbol: string;
  market: string;
  timeframe: string;
  since_days: number;
  bars_used: number;
  train_ratio: number;
  monte_carlo_runs: number;
  monte_carlo_block: number;
}

export interface StrategyBacktestResult {
  full_sample: BacktestRunMetrics;
  out_of_sample: BacktestOutOfSample | null;
  monte_carlo?: BacktestMonteCarlo;
  meta: BacktestMeta;
}
