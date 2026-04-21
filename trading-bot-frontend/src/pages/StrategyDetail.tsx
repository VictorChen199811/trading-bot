import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { api } from "@/lib/api";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { Input, Label, Select } from "@/components/ui/Input";
import { Badge } from "@/components/ui/Badge";
import { LiveBadge } from "@/components/LiveBadge";
import { GridChart } from "@/components/GridChart";
import { positionAvgEntryPrice, positionUnrealizedLoss } from "@/lib/positionMetrics";
import { cn, formatTime, formatWithUnit, parseSymbolParts } from "@/lib/utils";
import type {
  BacktestRunMetrics,
  Fill,
  GridLevel,
  LogEntry,
  Order,
  PnLPoint,
  StrategyBacktestResult,
  StrategyStatus,
} from "@/types";

const statusTone: Record<StrategyStatus, "success" | "warn" | "neutral" | "danger"> = {
  running: "success",
  paused: "warn",
  pending: "neutral",
  stopped: "neutral",
  error: "danger",
};

export default function StrategyDetail() {
  const { id } = useParams();
  const sid = Number(id);
  const navigate = useNavigate();
  const location = useLocation();
  const qc = useQueryClient();
  const backtestAnchorRef = useRef<HTMLDivElement>(null);

  const strategyQ = useQuery({
    queryKey: ["strategy", sid],
    queryFn: () => api.strategy(sid),
    enabled: Number.isFinite(sid),
  });
  const ordersQ = useQuery({
    queryKey: ["orders", sid],
    queryFn: () => api.orders(sid),
    enabled: Number.isFinite(sid),
  });
  const fillsQ = useQuery({
    queryKey: ["fills", sid],
    queryFn: () => api.fills(sid),
    enabled: Number.isFinite(sid),
  });
  const gridQ = useQuery({
    queryKey: ["grid-levels", sid],
    queryFn: () => api.gridLevels(sid),
    enabled: Number.isFinite(sid),
  });
  const pnlQ = useQuery({
    queryKey: ["pnl", sid],
    queryFn: () => api.pnl(sid),
    enabled: Number.isFinite(sid),
  });
  const logsQ = useQuery({
    queryKey: ["logs", sid],
    queryFn: () => api.logs(sid),
    enabled: Number.isFinite(sid),
    refetchInterval: 3_000,
  });

  const act = useMutation({
    mutationFn: (action: "start" | "pause" | "resume" | "stop") =>
      api.action(sid, action, action === "stop"),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["strategy", sid] }),
  });
  const del = useMutation({
    mutationFn: () => api.deleteStrategy(sid, true),
    onSuccess: () => navigate("/strategies"),
  });

  const s = strategyQ.data;
  useEffect(() => {
    if (strategyQ.isLoading || !s) return;
    if (location.hash !== "#strategy-backtest") return;
    const el = backtestAnchorRef.current;
    if (!el) return;
    requestAnimationFrame(() => {
      el.scrollIntoView({ behavior: "smooth", block: "start" });
    });
  }, [strategyQ.isLoading, s, location.hash]);

  if (strategyQ.isLoading || !s) {
    return <div className="text-muted">載入中…</div>;
  }
  const pnl = s.realized_pnl + s.unrealized_pnl;
  const pnlColor = pnl > 0 ? "text-success" : pnl < 0 ? "text-danger" : "text-muted";
  const openOrders = (ordersQ.data ?? []).filter((o) => o.status === "new");
  const { base: baseAsset, quote: quoteAsset } = parseSymbolParts(s.symbol);
  const upperBand = Number(s.params?.upper_price);
  const lowerBand = Number(s.params?.lower_price);
  const avgEntry = positionAvgEntryPrice(s.last_price, s.unrealized_pnl, s.base_balance);
  const lossOnly = positionUnrealizedLoss(s.unrealized_pnl);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-3">
            <Link to="/strategies" className="text-muted text-sm hover:text-text">
              ← 返回列表
            </Link>
          </div>
          <h1 className="text-2xl font-semibold mt-1 flex items-center gap-3">
            {s.name}
            <LiveBadge mode={s.mode} />
            <Badge tone={statusTone[s.status]}>{s.status}</Badge>
          </h1>
          <div className="text-sm text-muted mt-1">
            {s.symbol} · {s.market === "futures" ? "合約" : "現貨"} ·
            建立於 {formatTime(s.created_at)}
          </div>
        </div>
        <div className="flex items-center gap-2">
          {(s.status === "pending" ||
            s.status === "stopped" ||
            s.status === "error") && (
            <Button onClick={() => act.mutate("start")}>啟動</Button>
          )}
          {s.status === "running" && (
            <Button variant="secondary" onClick={() => act.mutate("pause")}>
              暫停
            </Button>
          )}
          {s.status === "paused" && (
            <Button onClick={() => act.mutate("resume")}>恢復</Button>
          )}
          {(s.status === "running" || s.status === "paused") && (
            <Button variant="danger" onClick={() => act.mutate("stop")}>
              停止並清倉
            </Button>
          )}
          <Button
            variant="outline"
            onClick={() => {
              if (confirm("刪除策略?會先清倉。")) del.mutate();
            }}
          >
            刪除
          </Button>
        </div>
      </div>

      {s.last_error && (
        <div className="p-3 rounded-md bg-danger/20 text-danger text-sm">
          錯誤: {s.last_error}
        </div>
      )}

      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-4">
        <Stat label="當前價格" value={formatWithUnit(s.last_price, quoteAsset, 4)} />
        <Stat label="模擬餘額" value={formatWithUnit(s.virtual_balance, "USDT")} />
        <Stat label="持倉" value={formatWithUnit(s.base_balance, baseAsset, 6)} />
        <Stat
          label="持倉均價（成本）"
          value={
            avgEntry !== null ? formatWithUnit(avgEntry, quoteAsset, 4) : "—"
          }
        />
        <Stat
          label="未實現"
          value={formatWithUnit(s.unrealized_pnl, "USDT")}
          valueClass={
            s.unrealized_pnl >= 0 ? "text-success" : "text-danger"
          }
        />
        <Stat
          label="持倉虧損（浮虧金額）"
          value={
            lossOnly !== null
              ? formatWithUnit(Math.abs(lossOnly), "USDT")
              : "—"
          }
          valueClass={lossOnly !== null ? "text-danger" : undefined}
        />
        <Stat
          label="已實現"
          value={formatWithUnit(s.realized_pnl, "USDT")}
          valueClass={s.realized_pnl >= 0 ? "text-success" : "text-danger"}
        />
        <Stat
          label="總 PnL"
          value={formatWithUnit(pnl, "USDT")}
          valueClass={pnlColor}
        />
      </div>
      <p className="text-xs text-muted">
        持倉均價由當前價與未實現推算；無持倉為「—」。持倉虧損僅在未實現為負時顯示浮虧金額。
      </p>

      <Card>
        <CardHeader>
          <CardTitle>價格 / 網格視覺化</CardTitle>
        </CardHeader>
        <CardBody>
          <GridChart
            pnl={pnlQ.data ?? []}
            fills={fillsQ.data ?? []}
            gridLevels={gridQ.data ?? []}
            lastPrice={s.last_price}
            priceUnit={quoteAsset}
            upperPrice={Number.isFinite(upperBand) ? upperBand : undefined}
            lowerPrice={Number.isFinite(lowerBand) ? lowerBand : undefined}
          />
        </CardBody>
      </Card>

      <div id="strategy-backtest" ref={backtestAnchorRef} className="scroll-mt-24">
        <BacktestCard strategyId={sid} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <Card>
          <CardHeader>
            <CardTitle>
              當前掛單 ({openOrders.length})
            </CardTitle>
          </CardHeader>
          <CardBody>
            <OrderTable orders={openOrders} baseAsset={baseAsset} quoteAsset={quoteAsset} />
          </CardBody>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>成交歷史</CardTitle>
          </CardHeader>
          <CardBody>
            <FillTable fills={fillsQ.data ?? []} baseAsset={baseAsset} quoteAsset={quoteAsset} />
          </CardBody>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>即時日誌</CardTitle>
        </CardHeader>
        <CardBody>
          <LogPanel logs={logsQ.data ?? []} />
        </CardBody>
      </Card>
    </div>
  );
}

function clampInt(raw: string, min: number, max: number, fallback: number): number {
  const n = parseInt(raw, 10);
  if (!Number.isFinite(n)) return fallback;
  return Math.min(max, Math.max(min, n));
}

function clampFloat(raw: string, min: number, max: number, fallback: number): number {
  const n = parseFloat(raw);
  if (!Number.isFinite(n)) return fallback;
  return Math.min(max, Math.max(min, n));
}

function BacktestCard({ strategyId }: { strategyId: number }) {
  const [timeframe, setTimeframe] = useState("4h");
  const [sinceDays, setSinceDays] = useState("90");
  const [trainRatio, setTrainRatio] = useState("0.7");
  const [mcRuns, setMcRuns] = useState("80");
  const [mcBlock, setMcBlock] = useState("24");
  const [seed, setSeed] = useState("");
  const [result, setResult] = useState<StrategyBacktestResult | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const bt = useMutation({
    mutationFn: () => {
      const tf = (timeframe || "4h").trim().slice(0, 8) || "4h";
      const since_days = clampInt(sinceDays, 1, 730, 60);
      const train_ratio = clampFloat(trainRatio, 0.05, 0.95, 0.7);
      const monte_carlo_runs = clampInt(mcRuns, 0, 400, 0);
      const monte_carlo_block = clampInt(mcBlock, 1, 500, 24);
      const body: Record<string, number | string> = {
        timeframe: tf,
        since_days,
        train_ratio,
        monte_carlo_runs,
        monte_carlo_block,
      };
      const s = seed.trim();
      if (s !== "") {
        const rs = parseInt(s, 10);
        if (Number.isFinite(rs)) body.random_seed = rs;
      }
      return api.strategyBacktest(strategyId, body);
    },
    onSuccess: (data) => {
      setResult(data);
      setErr(null);
    },
    onError: (e: Error) => {
      setErr(e.message);
      setResult(null);
    },
  });

  return (
    <Card>
      <CardHeader>
        <CardTitle>歷史回測 · 樣本外 · 蒙地卡羅</CardTitle>
      </CardHeader>
      <CardBody className="space-y-4">
        <p className="text-sm text-muted">
          使用 Binance 公開 K 線（主網歷史）以<strong>收盤價</strong>逐步重播 Paper
          撮合與網格邏輯。樣本外：依時間切分前段 in-sample / 後段 out-of-sample。蒙地卡羅：對報酬做<strong>區塊重抽樣</strong>（block
          bootstrap）合成多條價格路徑，觀察總報酬分佈（非參數、保留部分序列相關）。
        </p>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          <div>
            <Label>K 線週期</Label>
            <Select value={timeframe} onChange={(e) => setTimeframe(e.target.value)}>
              <option value="15m">15m</option>
              <option value="1h">1h</option>
              <option value="4h">4h</option>
              <option value="1d">1d</option>
            </Select>
          </div>
          <div>
            <Label>回溯天數</Label>
            <Input
              type="number"
              min={7}
              max={730}
              value={sinceDays}
              onChange={(e) => setSinceDays(e.target.value)}
            />
          </div>
          <div>
            <Label>樣本內比例（其餘為樣本外）</Label>
            <Input
              type="number"
              step="0.05"
              min={0.1}
              max={0.9}
              value={trainRatio}
              onChange={(e) => setTrainRatio(e.target.value)}
            />
          </div>
          <div>
            <Label>蒙地卡羅次數（0＝跳過）</Label>
            <Input
              type="number"
              min={0}
              max={400}
              value={mcRuns}
              onChange={(e) => setMcRuns(e.target.value)}
            />
          </div>
          <div>
            <Label>蒙地卡羅區塊長度（根數）</Label>
            <Input
              type="number"
              min={1}
              max={200}
              value={mcBlock}
              onChange={(e) => setMcBlock(e.target.value)}
            />
          </div>
          <div>
            <Label>隨機種子（可空白）</Label>
            <Input value={seed} onChange={(e) => setSeed(e.target.value)} placeholder="例: 42" />
          </div>
        </div>
        {err && <div className="text-sm text-danger bg-danger/10 rounded-md p-2">{err}</div>}
        <div className="flex justify-end">
          <Button type="button" onClick={() => bt.mutate()} disabled={bt.isPending}>
            {bt.isPending ? "計算中…" : "執行測試"}
          </Button>
        </div>
        {result && <BacktestResultView data={result} />}
      </CardBody>
    </Card>
  );
}

function BacktestResultView({ data }: { data: StrategyBacktestResult }) {
  const m = data.meta;
  return (
    <div className="space-y-4 border-t border-border pt-4 text-sm">
      <div className="text-muted">
        {m.symbol} · {m.market} · {m.timeframe} · 共 {m.bars_used} 根 K 線 · 回溯 {m.since_days}{" "}
        天
      </div>
      <div>
        <h4 className="font-semibold text-text mb-2">全樣本</h4>
        <MetricsTable row={data.full_sample} />
      </div>
      {data.out_of_sample && (
        <div>
          <h4 className="font-semibold text-text mb-2">
            樣本外（切分索引 {data.out_of_sample.split_bar_index}）
          </h4>
          <p className="text-xs text-muted mb-2">
            樣本內 {data.out_of_sample.train_bars} 根 · 樣本外 {data.out_of_sample.test_bars} 根
          </p>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <div className="text-xs text-muted mb-1">In-sample</div>
              <MetricsTable row={data.out_of_sample.in_sample} />
            </div>
            <div>
              <div className="text-xs text-muted mb-1">Out-of-sample</div>
              <MetricsTable row={data.out_of_sample.out_of_sample_run} />
            </div>
          </div>
        </div>
      )}
      {data.monte_carlo && (
        <div>
          <h4 className="font-semibold text-text mb-2">
            蒙地卡羅（{data.monte_carlo.runs} 次 · 區塊 {data.monte_carlo.block_size}）
          </h4>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 font-mono text-xs">
            <div>
              <div className="text-muted">報酬均值 %</div>
              <div>{data.monte_carlo.total_return_pct_mean}</div>
            </div>
            <div>
              <div className="text-muted">標準差 %</div>
              <div>{data.monte_carlo.total_return_pct_std}</div>
            </div>
            <div>
              <div className="text-muted">P5 / P50 / P95 %</div>
              <div>
                {data.monte_carlo.total_return_pct_p5} / {data.monte_carlo.total_return_pct_p50} /{" "}
                {data.monte_carlo.total_return_pct_p95}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function MetricsTable({ row }: { row: BacktestRunMetrics }) {
  return (
    <div className="grid grid-cols-2 sm:grid-cols-3 gap-x-4 gap-y-2 font-mono text-xs">
      <MetricKV label="K 線數" value={String(row.bars)} />
      <MetricKV label="成交次數" value={String(row.fills)} />
      <MetricKV label="期初權益 USDT" value={String(row.initial_equity)} />
      <MetricKV label="期末權益 USDT" value={String(row.final_equity)} />
      <MetricKV label="已實現 PnL" value={String(row.realized_pnl)} />
      <MetricKV label="期末浮盈" value={String(row.unrealized_pnl_end)} />
      <MetricKV label="總報酬 %" value={String(row.total_return_pct)} />
      <MetricKV label="最大回撤 %" value={String(row.max_drawdown_pct)} />
      <MetricKV label="中止原因" value={row.stopped_reason ?? "—"} />
    </div>
  );
}

function MetricKV({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <div className="text-muted">{label}</div>
      <div className="text-text">{value}</div>
    </div>
  );
}

function Stat({
  label,
  value,
  valueClass,
}: {
  label: string;
  value: string;
  valueClass?: string;
}) {
  return (
    <Card>
      <CardBody className="pt-5">
        <div className="text-[10px] uppercase tracking-wider text-muted">
          {label}
        </div>
        <div className={cn("mt-1.5 font-mono text-lg", valueClass)}>{value}</div>
      </CardBody>
    </Card>
  );
}

function OrderTable({
  orders,
  baseAsset,
  quoteAsset,
}: {
  orders: Order[];
  baseAsset: string;
  quoteAsset: string;
}) {
  if (orders.length === 0) {
    return <div className="text-sm text-muted py-6 text-center">沒有掛單</div>;
  }
  return (
    <div className="overflow-x-auto">
      <table className="min-w-full text-sm">
        <thead>
          <tr className="text-xs text-muted border-b border-border">
            <th className="text-left py-2">方向</th>
            <th className="text-right">價格 ({quoteAsset})</th>
            <th className="text-right">數量 ({baseAsset})</th>
            <th className="text-right">狀態</th>
            <th className="text-right">時間</th>
          </tr>
        </thead>
        <tbody>
          {orders.map((o) => (
            <tr key={o.id} className="border-b border-border/30">
              <td className="py-1.5">
                <Badge tone={o.side === "buy" ? "success" : "danger"}>
                  {o.side === "buy" ? "買 BUY" : "賣 SELL"}
                </Badge>
              </td>
              <td className="text-right font-mono">
                {formatWithUnit(o.price, quoteAsset, 4)}
              </td>
              <td className="text-right font-mono">
                {formatWithUnit(o.quantity, baseAsset, 6)}
              </td>
              <td className="text-right">{o.status}</td>
              <td className="text-right text-xs text-muted">
                {formatTime(o.created_at)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function FillTable({
  fills,
  baseAsset,
  quoteAsset,
}: {
  fills: Fill[];
  baseAsset: string;
  quoteAsset: string;
}) {
  if (fills.length === 0) {
    return <div className="text-sm text-muted py-6 text-center">還沒有成交</div>;
  }
  return (
    <div className="overflow-x-auto max-h-[380px] overflow-y-auto">
      <table className="min-w-full text-sm">
        <thead className="sticky top-0 bg-surface">
          <tr className="text-xs text-muted border-b border-border">
            <th className="text-left py-2">方向</th>
            <th className="text-right">價格 ({quoteAsset})</th>
            <th className="text-right">數量 ({baseAsset})</th>
            <th className="text-right">手續費 ({quoteAsset})</th>
            <th className="text-right">時間</th>
          </tr>
        </thead>
        <tbody>
          {fills.map((f) => (
            <tr key={f.id} className="border-b border-border/30">
              <td className="py-1.5">
                <Badge tone={f.side === "buy" ? "success" : "danger"}>
                  {f.side === "buy" ? "買" : "賣"}
                </Badge>
              </td>
              <td className="text-right font-mono">
                {formatWithUnit(f.price, quoteAsset, 4)}
              </td>
              <td className="text-right font-mono">
                {formatWithUnit(f.quantity, baseAsset, 6)}
              </td>
              <td className="text-right font-mono text-muted">
                {formatWithUnit(f.fee, quoteAsset, 4)}
              </td>
              <td className="text-right text-xs text-muted">
                {formatTime(f.created_at)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function LogPanel({ logs }: { logs: LogEntry[] }) {
  if (logs.length === 0) {
    return <div className="text-sm text-muted py-6 text-center">暫無日誌</div>;
  }
  return (
    <div className="max-h-[300px] overflow-y-auto font-mono text-xs space-y-1">
      {logs.map((l) => (
        <div key={l.id} className="flex gap-3">
          <span className="text-muted">{formatTime(l.created_at)}</span>
          <span
            className={cn(
              "w-14",
              l.level === "ERROR"
                ? "text-danger"
                : l.level === "WARNING"
                  ? "text-warn"
                  : "text-accent",
            )}
          >
            {l.level}
          </span>
          <span className="flex-1">{l.message}</span>
        </div>
      ))}
    </div>
  );
}
