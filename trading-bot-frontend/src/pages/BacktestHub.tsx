import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api } from "@/lib/api";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { LiveBadge } from "@/components/LiveBadge";
import { cn } from "@/lib/utils";

const BACKTEST_HASH = "strategy-backtest";

export default function BacktestHub() {
  const q = useQuery({ queryKey: ["strategies"], queryFn: api.strategies });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">策略回測</h1>
        <p className="text-sm text-muted mt-1 max-w-2xl">
          歷史 K 線重播、樣本外切分與蒙地卡羅區塊重抽樣皆在<strong>各策略詳情頁</strong>執行。請選擇策略後點「前往回測」將捲動至該頁的回測區塊。
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>選擇策略</CardTitle>
        </CardHeader>
        <CardBody>
          {q.isLoading ? (
            <p className="text-sm text-muted">載入中…</p>
          ) : !q.data?.length ? (
            <p className="text-sm text-muted">
              尚無策略。請先到「建立策略」新增一筆，或從「策略」列表確認。
            </p>
          ) : (
            <ul className="divide-y divide-border">
              {q.data.map((s) => (
                <li
                  key={s.id}
                  className="flex flex-wrap items-center justify-between gap-3 py-3 first:pt-0"
                >
                  <div className="min-w-0">
                    <div className="font-medium truncate">{s.name}</div>
                    <div className="text-xs text-muted mt-0.5 flex flex-wrap items-center gap-2">
                      <span className="font-mono">{s.symbol}</span>
                      <span>·</span>
                      <span>{s.market === "futures" ? "合約" : "現貨"}</span>
                      <LiveBadge mode={s.mode} />
                      <Badge tone="neutral">{s.status}</Badge>
                    </div>
                  </div>
                  <Link
                    to={`/strategies/${s.id}#${BACKTEST_HASH}`}
                    className={cn(
                      "inline-flex items-center justify-center rounded-md font-medium transition-colors shrink-0",
                      "h-8 px-3 text-xs",
                      "bg-transparent border border-border hover:bg-surface text-text",
                    )}
                  >
                    前往回測
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </CardBody>
      </Card>
    </div>
  );
}
