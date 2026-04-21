import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { Card, CardBody } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { formatWithUnit, cn } from "@/lib/utils";
import { Link } from "react-router-dom";
import type { Strategy } from "@/types";

export default function Overview() {
  const status = useQuery({ queryKey: ["system-status"], queryFn: api.systemStatus });
  const strategies = useQuery({ queryKey: ["strategies"], queryFn: api.strategies });

  const list = strategies.data ?? [];
  const running = list.filter((s) => s.status === "running");
  const paused = list.filter((s) => s.status === "paused");
  const live = list.filter((s) => s.mode === "live");
  const paper = list.filter((s) => s.mode === "paper");

  const totalEquity = list.reduce((sum, s) => sum + (s.virtual_balance || 0), 0);
  const totalRealized = list.reduce((sum, s) => sum + (s.realized_pnl || 0), 0);
  const totalUnrealized = list.reduce((sum, s) => sum + (s.unrealized_pnl || 0), 0);
  const totalPnl = totalRealized + totalUnrealized;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold">總覽</h1>
          <p className="text-sm text-muted mt-1">
            {status.data?.binance_env === "testnet"
              ? "目前連接 Binance TESTNET"
              : "目前連接 Binance MAINNET"}
            {status.data?.kill_switch && (
              <span className="ml-3 text-danger font-medium">
                ● KILL SWITCH 啟動中
              </span>
            )}
          </p>
        </div>
        <Link
          to="/strategies/new"
          className="inline-flex items-center h-9 px-4 rounded-md bg-accent text-white text-sm font-medium hover:opacity-90"
        >
          + 建立策略
        </Link>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <StatCard label="總權益" value={formatWithUnit(totalEquity, "USDT")} />
        <StatCard
          label="總 PnL"
          value={formatWithUnit(totalPnl, "USDT")}
          valueClass={cn(
            totalPnl > 0 ? "text-success" : totalPnl < 0 ? "text-danger" : "",
          )}
        />
        <StatCard
          label="運行中策略"
          value={`${running.length} / ${list.length} 個`}
          hint={paused.length ? `${paused.length} 已暫停` : undefined}
        />
        <StatCard
          label="Paper / Live 分佈"
          value={`${paper.length} / ${live.length} 個`}
          hint={live.length > 0 ? "有實盤策略運行" : "全為模擬"}
        />
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <Card>
          <CardBody className="pt-5">
            <h3 className="font-semibold mb-3">運行中策略</h3>
            {running.length === 0 ? (
              <div className="text-sm text-muted">沒有運行中的策略</div>
            ) : (
              <ul className="space-y-2">
                {running.map((s) => (
                  <MiniRow key={s.id} s={s} />
                ))}
              </ul>
            )}
          </CardBody>
        </Card>
        <Card>
          <CardBody className="pt-5">
            <h3 className="font-semibold mb-3">系統資訊</h3>
            <dl className="text-sm space-y-2">
              <InfoRow label="Binance 環境" value={status.data?.binance_env ?? "-"} />
              <InfoRow
                label="API Key 設定"
                value={
                  status.data?.live_credentials_configured
                    ? "已配置"
                    : "未配置(只能跑 Paper)"
                }
              />
              <InfoRow
                label="Kill Switch"
                value={status.data?.kill_switch ? "啟動" : "關閉"}
              />
              <InfoRow
                label="總策略數"
                value={
                  status.data?.total_strategies != null
                    ? `${status.data.total_strategies} 個`
                    : "-"
                }
              />
            </dl>
          </CardBody>
        </Card>
      </div>
    </div>
  );
}

function StatCard({
  label,
  value,
  valueClass,
  hint,
}: {
  label: string;
  value: string;
  valueClass?: string;
  hint?: string;
}) {
  return (
    <Card>
      <CardBody className="pt-5">
        <div className="text-[10px] uppercase tracking-wider text-muted">
          {label}
        </div>
        <div className={cn("mt-2 font-mono text-xl", valueClass)}>{value}</div>
        {hint && <div className="text-xs text-muted mt-1">{hint}</div>}
      </CardBody>
    </Card>
  );
}

function InfoRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between">
      <dt className="text-muted">{label}</dt>
      <dd className="font-mono">{value}</dd>
    </div>
  );
}

function MiniRow({ s }: { s: Strategy }) {
  const pnl = s.realized_pnl + s.unrealized_pnl;
  return (
    <li>
      <Link
        to={`/strategies/${s.id}`}
        className="flex items-center justify-between py-1.5 hover:bg-border/30 rounded px-2 -mx-2"
      >
        <span className="flex items-center gap-2">
          <Badge tone={s.mode === "live" ? "live" : "paper"}>
            {s.mode === "live" ? "LIVE" : "PAPER"}
          </Badge>
          <span className="font-medium">{s.name}</span>
          <span className="text-xs text-muted">{s.symbol}</span>
        </span>
        <span
          className={cn(
            "font-mono text-sm",
            pnl > 0 ? "text-success" : pnl < 0 ? "text-danger" : "",
          )}
        >
          {formatWithUnit(pnl, "USDT")}
        </span>
      </Link>
    </li>
  );
}
