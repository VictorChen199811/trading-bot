import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { StrategyCard } from "@/components/StrategyCard";
import { Link } from "react-router-dom";
import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { cn } from "@/lib/utils";
import type { Mode, StrategyStatus } from "@/types";

type Filter = "all" | Mode | StrategyStatus;

export default function Strategies() {
  const [filter, setFilter] = useState<Filter>("all");
  const q = useQuery({ queryKey: ["strategies"], queryFn: api.strategies });

  const list = (q.data ?? []).filter((s) => {
    if (filter === "all") return true;
    if (filter === "paper" || filter === "live") return s.mode === filter;
    return s.status === filter;
  });

  const filters: { v: Filter; label: string }[] = [
    { v: "all", label: "全部" },
    { v: "running", label: "運行中" },
    { v: "paused", label: "暫停" },
    { v: "stopped", label: "已停止" },
    { v: "paper", label: "模擬" },
    { v: "live", label: "實盤" },
  ];

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <h1 className="text-2xl font-semibold">策略</h1>
        <Link
          to="/strategies/new"
          className="inline-flex items-center h-9 px-4 rounded-md bg-accent text-white text-sm font-medium hover:opacity-90"
        >
          + 建立策略
        </Link>
      </div>

      <div className="flex items-center gap-2 flex-wrap">
        {filters.map((f) => (
          <Button
            key={f.v}
            size="sm"
            variant={filter === f.v ? "primary" : "outline"}
            onClick={() => setFilter(f.v)}
            className={cn(
              filter !== f.v && "text-muted",
            )}
          >
            {f.label}
          </Button>
        ))}
      </div>

      {q.isLoading ? (
        <div className="text-muted text-sm">載入中…</div>
      ) : list.length === 0 ? (
        <div className="text-center text-muted py-20">
          沒有符合條件的策略。
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {list.map((s) => (
            <StrategyCard key={s.id} s={s} />
          ))}
        </div>
      )}
    </div>
  );
}
