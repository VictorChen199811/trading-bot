import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { cn } from "@/lib/utils";
import { KillSwitch } from "@/components/KillSwitch";
import { useAppStore } from "@/store";
import { clearToken } from "@/lib/authToken";
import { wsClient } from "@/lib/ws";
import { useWebSocket } from "@/hooks/useWebSocket";
import { Button } from "@/components/ui/Button";
import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useRef } from "react";
import type { WsMessage } from "@/types";

const navItems = [
  { to: "/", label: "總覽" },
  { to: "/strategies", label: "策略" },
  { to: "/cryptopulse", label: "CryptoPulse" },
  { to: "/backtest", label: "回測" },
  { to: "/strategies/new", label: "建立策略" },
  { to: "/settings", label: "設定" },
];

export function Layout() {
  const wsConnected = useAppStore((s) => s.wsConnected);
  const authRequired = useAppStore((s) => s.authRequired);
  const theme = useAppStore((s) => s.theme);
  const toggleTheme = useAppStore((s) => s.toggleTheme);
  const qc = useQueryClient();
  const navigate = useNavigate();
  const tickInvalidateAtRef = useRef<Map<number, number>>(new Map());

  const handler = useCallback(
    (msg: WsMessage) => {
      // Centralised cache invalidation on server-side events.
      if (msg.event === "strategy.update" || msg.event === "strategy.deleted") {
        qc.invalidateQueries({ queryKey: ["strategies"] });
        qc.invalidateQueries({ queryKey: ["system-status"] });
        const id = (msg.payload as { id?: number })?.id;
        if (id) qc.invalidateQueries({ queryKey: ["strategy", id] });
      } else if (msg.event === "order.filled") {
        const id = (msg.payload as { strategy_id?: number })?.strategy_id;
        if (id) {
          qc.invalidateQueries({ queryKey: ["fills", id] });
          qc.invalidateQueries({ queryKey: ["orders", id] });
          qc.invalidateQueries({ queryKey: ["grid-levels", id] });
          qc.invalidateQueries({ queryKey: ["pnl", id] });
          qc.invalidateQueries({ queryKey: ["strategy", id] });
        }
        qc.invalidateQueries({ queryKey: ["strategies"] });
      } else if (msg.event === "price.tick") {
        const id = (msg.payload as { strategy_id?: number })?.strategy_id;
        if (!id) return;
        const now = Date.now();
        const prev = tickInvalidateAtRef.current.get(id) ?? 0;
        // Throttle to avoid over-fetching on high-frequency ticks.
        if (now - prev < 3_000) return;
        tickInvalidateAtRef.current.set(id, now);
        qc.invalidateQueries({ queryKey: ["strategy", id] });
        qc.invalidateQueries({ queryKey: ["pnl", id] });
      } else if (msg.event === "log") {
        const id = (msg.payload as { strategy_id?: number })?.strategy_id;
        if (id) qc.invalidateQueries({ queryKey: ["logs", id] });
      }
    },
    [qc],
  );
  useWebSocket(handler);

  return (
    <div className="min-h-screen flex flex-col">
      <header className="sticky top-0 z-40 border-b border-border bg-surface/70 backdrop-blur">
        <div className="mx-auto max-w-7xl flex items-center gap-6 px-6 h-14">
          <button
            className="font-semibold tracking-wide"
            onClick={() => navigate("/")}
          >
            <span className="text-accent">◆</span> Binance Grid Bot
          </button>
          <nav className="flex gap-1">
            {navItems.map((i) => (
              <NavLink
                key={i.to}
                to={i.to}
                end={i.to === "/"}
                className={({ isActive }) =>
                  cn(
                    "px-3 py-1.5 rounded-md text-sm transition-colors",
                    isActive
                      ? "bg-accent/20 text-accent"
                      : "text-muted hover:text-text hover:bg-surface",
                  )
                }
              >
                {i.label}
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-3">
            <span
              className={cn(
                "text-xs inline-flex items-center gap-1.5",
                wsConnected ? "text-success" : "text-muted",
              )}
            >
              <span
                className={cn(
                  "w-2 h-2 rounded-full",
                  wsConnected ? "bg-success animate-pulse" : "bg-muted",
                )}
              />
              {wsConnected ? "LIVE" : "離線"}
            </span>
            <Button variant="ghost" size="sm" onClick={toggleTheme}>
              {theme === "dark" ? "☾" : "☀"}
            </Button>
            {authRequired ? (
              <Button
                variant="ghost"
                size="sm"
                onClick={() => {
                  wsClient.stop();
                  clearToken();
                  navigate("/login");
                }}
              >
                登出
              </Button>
            ) : null}
            <KillSwitch />
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-7xl w-full px-6 py-6 flex-1">
        <Outlet />
      </main>
      <footer className="border-t border-border py-4 text-center text-xs text-muted">
        僅供研究與回測用途,實盤交易請自行承擔風險
      </footer>
    </div>
  );
}
