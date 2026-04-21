import type {
  CryptoPulseLogEntry,
  CryptoPulseStatus,
  Fill,
  GridLevel,
  LogEntry,
  Order,
  PnLPoint,
  Strategy,
  StrategyBacktestResult,
  SystemStatus,
} from "@/types";
import { clearToken, getToken } from "@/lib/authToken";
import { useAppStore } from "@/store";

const BASE = "/api";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (!headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const res = await fetch(`${BASE}${path}`, {
    ...init,
    headers,
  });
  if (res.status === 401 && useAppStore.getState().authRequired) {
    clearToken();
    if (!path.startsWith("/auth/login")) {
      window.location.assign("/login");
    }
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail ?? JSON.stringify(body);
    } catch {
      /* ignore */
    }
    throw new Error(`${res.status} ${detail}`);
  }
  if (res.status === 204) return null as T;
  return (await res.json()) as T;
}

export const api = {
  systemStatus: () => request<SystemStatus>("/system/status"),
  settings: () => request<Record<string, unknown>>("/system/settings"),
  killSwitch: (on: boolean) =>
    request<{ kill_switch: boolean }>("/system/kill-switch", {
      method: "POST",
      body: JSON.stringify({ on }),
    }),

  strategies: () => request<Strategy[]>("/strategies"),
  strategy: (id: number) => request<Strategy>(`/strategies/${id}`),
  createStrategy: (payload: unknown) =>
    request<Strategy>("/strategies", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteStrategy: (id: number, liquidate = false) =>
    request<{ ok: boolean }>(`/strategies/${id}?liquidate=${liquidate}`, {
      method: "DELETE",
    }),
  action: (id: number, action: string, liquidate = false) =>
    request<{ ok: boolean }>(`/strategies/${id}/action`, {
      method: "POST",
      body: JSON.stringify({ action, liquidate }),
    }),

  orders: (id: number) => request<Order[]>(`/strategies/${id}/orders`),
  fills: (id: number) => request<Fill[]>(`/strategies/${id}/fills`),
  gridLevels: (id: number) => request<GridLevel[]>(`/strategies/${id}/grid-levels`),
  pnl: (id: number) => request<PnLPoint[]>(`/strategies/${id}/pnl`),
  logs: (id: number) => request<LogEntry[]>(`/strategies/${id}/logs`),

  strategyBacktest: (id: number, body: Record<string, unknown>) =>
    request<StrategyBacktestResult>(`/strategies/${id}/backtest`, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  marketPrice: (market: string, symbol: string) =>
    request<{ market: string; symbol: string; price: number }>(
      `/market/price?market=${encodeURIComponent(market)}&symbol=${encodeURIComponent(symbol)}`,
    ),

  cryptopulseStatus: () => request<CryptoPulseStatus>("/cryptopulse/status"),
  cryptopulseConfig: (body: {
    enabled?: boolean;
    dry_run?: boolean;
    paused?: boolean;
    symbol?: string;
    margin_usdt?: number;
    leverage?: number;
    stop_pct?: number;
    take_pct?: number;
    poll_sec?: number;
  }) =>
    request<CryptoPulseStatus>("/cryptopulse/config", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  cryptopulseLogs: (limit = 100) =>
    request<CryptoPulseLogEntry[]>(`/cryptopulse/logs?limit=${limit}`),

  health: () =>
    request<{ ok: boolean; time: string; auth_enabled: boolean }>("/health"),
  login: (username: string, password: string) =>
    request<{ access_token: string; token_type: string; expires_in_hours: number }>(
      "/auth/login",
      {
        method: "POST",
        body: JSON.stringify({ username, password }),
      },
    ),
};
