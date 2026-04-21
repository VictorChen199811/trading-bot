import { Link } from "react-router-dom";
import { Card, CardBody } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { Badge } from "@/components/ui/Badge";
import { LiveBadge } from "@/components/LiveBadge";
import { positionAvgEntryPrice, positionUnrealizedLoss } from "@/lib/positionMetrics";
import { formatWithUnit, parseSymbolParts } from "@/lib/utils";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { Strategy, StrategyStatus } from "@/types";
import { cn } from "@/lib/utils";

const statusTone: Record<StrategyStatus, "success" | "neutral" | "warn" | "danger"> = {
  running: "success",
  paused: "warn",
  pending: "neutral",
  stopped: "neutral",
  error: "danger",
};

const statusLabel: Record<StrategyStatus, string> = {
  running: "運行中",
  paused: "已暫停",
  pending: "待啟動",
  stopped: "已停止",
  error: "錯誤",
};

export function StrategyCard({ s }: { s: Strategy }) {
  const qc = useQueryClient();
  const act = useMutation({
    mutationFn: (action: "start" | "pause" | "resume" | "stop") =>
      api.action(s.id, action, action === "stop"),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["strategies"] }),
  });
  const del = useMutation({
    mutationFn: () => api.deleteStrategy(s.id, true),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["strategies"] }),
  });

  const pnl = s.realized_pnl + s.unrealized_pnl;
  const pnlColor = pnl > 0 ? "text-success" : pnl < 0 ? "text-danger" : "text-muted";
  const { base: baseAsset, quote: quoteAsset } = parseSymbolParts(s.symbol);
  const avgEntry = positionAvgEntryPrice(s.last_price, s.unrealized_pnl, s.base_balance);
  const lossOnly = positionUnrealizedLoss(s.unrealized_pnl);

  const showPlayable =
    s.status === "pending" || s.status === "stopped" || s.status === "error";
  const showPause = s.status === "running";
  const showResume = s.status === "paused";

  return (
    <Card>
      <CardBody className="pt-5">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <Link
              to={`/strategies/${s.id}`}
              className="font-semibold text-lg truncate hover:underline"
            >
              {s.name}
            </Link>
            <div className="text-xs text-muted mt-0.5">
              {s.symbol} · {s.market === "futures" ? "合約" : "現貨"}
            </div>
          </div>
          <div className="flex flex-col items-end gap-1">
            <LiveBadge mode={s.mode} />
            <Badge tone={statusTone[s.status]}>{statusLabel[s.status]}</Badge>
          </div>
        </div>

        <div className="grid grid-cols-3 gap-3 mt-5">
          <Metric label="當前價格" value={formatWithUnit(s.last_price, quoteAsset, 4)} />
          <Metric
            label="總 PnL"
            value={formatWithUnit(pnl, "USDT", 2)}
            valueClass={pnlColor}
          />
          <Metric label="成交次數" value={`${s.fills_count} 次`} />
          <Metric
            label="已實現"
            value={formatWithUnit(s.realized_pnl, "USDT", 2)}
            valueClass={cn(s.realized_pnl >= 0 ? "text-success" : "text-danger")}
          />
          <Metric
            label="未實現"
            value={formatWithUnit(s.unrealized_pnl, "USDT", 2)}
            valueClass={cn(
              s.unrealized_pnl >= 0 ? "text-success" : "text-danger",
            )}
          />
          <Metric label="持倉" value={formatWithUnit(s.base_balance, baseAsset, 4)} />
          <Metric
            label="持倉均價（成本）"
            value={
              avgEntry !== null
                ? formatWithUnit(avgEntry, quoteAsset, 4)
                : "—"
            }
          />
          <Metric
            label="持倉虧損（浮虧金額）"
            value={
              lossOnly !== null
                ? formatWithUnit(Math.abs(lossOnly), "USDT", 2)
                : "—"
            }
            valueClass={lossOnly !== null ? "text-danger" : undefined}
          />
        </div>

        <div className="flex items-center gap-2 mt-5">
          {showPlayable && (
            <Button size="sm" onClick={() => act.mutate("start")}>
              啟動
            </Button>
          )}
          {showPause && (
            <Button size="sm" variant="secondary" onClick={() => act.mutate("pause")}>
              暫停
            </Button>
          )}
          {showResume && (
            <Button size="sm" onClick={() => act.mutate("resume")}>
              恢復
            </Button>
          )}
          {(s.status === "running" || s.status === "paused") && (
            <Button
              size="sm"
              variant="danger"
              onClick={() => act.mutate("stop")}
            >
              停止並清倉
            </Button>
          )}
          <Button
            size="sm"
            variant="outline"
            onClick={() => {
              if (confirm(`刪除策略「${s.name}」?會先清倉。`)) del.mutate();
            }}
          >
            刪除
          </Button>
          <Link
            to={`/strategies/${s.id}`}
            className="ml-auto text-xs text-muted hover:text-accent"
          >
            查看詳情 →
          </Link>
        </div>
      </CardBody>
    </Card>
  );
}

function Metric({
  label,
  value,
  valueClass,
}: {
  label: string;
  value: string;
  valueClass?: string;
}) {
  return (
    <div>
      <div className="text-[10px] uppercase tracking-wider text-muted">
        {label}
      </div>
      <div className={cn("font-mono text-sm mt-0.5", valueClass)}>{value}</div>
    </div>
  );
}
