import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { Badge } from "@/components/ui/Badge";
import { CryptoPulseChart } from "@/components/CryptoPulseChart";
import { cn, formatPct, parseSymbolParts } from "@/lib/utils";
import type { CryptoPulseLogEntry } from "@/types";

function formatStateTime(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString();
}

function formatTime(iso: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? iso
    : d.toLocaleString("zh-TW", { hour12: false });
}

function fmt(n: number | null | undefined, digits = 4): string {
  if (n == null) return "—";
  return n.toFixed(digits);
}

const EVENT_TONE: Record<
  CryptoPulseLogEntry["event_type"],
  "success" | "accent" | "warn" | "danger" | "neutral"
> = {
  info: "neutral",
  signal: "accent",
  trade: "success",
  error: "danger",
};

const EVENT_LABEL: Record<CryptoPulseLogEntry["event_type"], string> = {
  info: "系統",
  signal: "訊號",
  trade: "下單",
  error: "錯誤",
};

function LogRow({ entry }: { entry: CryptoPulseLogEntry }) {
  const isSignal = entry.event_type === "signal";
  const isTrade = entry.event_type === "trade";

  return (
    <tr className="border-b border-border/50 hover:bg-surface/60 transition-colors align-top text-xs">
      {/* 時間 */}
      <td className="py-2 px-3 whitespace-nowrap font-mono text-muted">
        {formatTime(entry.created_at)}
      </td>

      {/* 類型 */}
      <td className="py-2 px-3">
        <Badge tone={EVENT_TONE[entry.event_type]}>
          {EVENT_LABEL[entry.event_type]}
        </Badge>
      </td>

      {/* 交易對 */}
      <td className="py-2 px-3 font-mono text-muted">
        {entry.symbol ?? "—"}
      </td>

      {/* 訊號指標 */}
      <td className="py-2 px-3">
        {isSignal && (
          <div className="space-y-0.5">
            <div>
              <span className="text-muted">原因：</span>
              <span className={cn(
                "font-mono",
                entry.signal_detected ? "text-success" : "text-muted",
              )}>
                {entry.reason ?? "—"}
              </span>
            </div>
            <div className="text-muted">
              收盤 <span className="text-foreground font-mono">{fmt(entry.close_price, 2)}</span>
              　EMA20 <span className="font-mono">{fmt(entry.ema20, 2)}</span>
              　EMA50 <span className="font-mono">{fmt(entry.ema50, 2)}</span>
              　RSI14 <span className={cn(
                "font-mono",
                entry.rsi14 != null && entry.rsi14 > 40 && entry.rsi14 < 60
                  ? "text-success"
                  : "text-warn",
              )}>
                {fmt(entry.rsi14, 1)}
              </span>
            </div>
          </div>
        )}
        {isTrade && (
          <div className="space-y-0.5">
            <div>
              <span className={cn(
                "font-semibold",
                entry.trade_ok ? "text-success" : "text-danger",
              )}>
                {entry.trade_ok ? "成功" : "失敗"}
              </span>
              {entry.bumped_min_notional && (
                <span className="ml-2 text-warn">（名義抬升）</span>
              )}
            </div>
            {entry.avg_entry != null && (
              <div className="text-muted">
                均價 <span className="text-foreground font-mono">{fmt(entry.avg_entry, 2)}</span>
                　數量 <span className="font-mono">{fmt(entry.amount, 6)}</span>
              </div>
            )}
          </div>
        )}
        {!isSignal && !isTrade && (
          <span className="text-muted text-xs break-all">{entry.message}</span>
        )}
      </td>

      {/* 模式 */}
      <td className="py-2 px-3 whitespace-nowrap">
        {entry.dry_run != null && (
          <Badge tone={entry.dry_run ? "accent" : "warn"}>
            {entry.dry_run ? "乾跑" : "實盤"}
          </Badge>
        )}
      </td>
    </tr>
  );
}

export default function CryptoPulsePage() {
  const qc = useQueryClient();

  const statusQ = useQuery({
    queryKey: ["cryptopulse-status"],
    queryFn: api.cryptopulseStatus,
    refetchInterval: 5_000,
  });

  const logsQ = useQuery({
    queryKey: ["cryptopulse-logs"],
    queryFn: () => api.cryptopulseLogs(100),
    refetchInterval: 10_000,
  });

  const cfg = useMutation({
    mutationFn: api.cryptopulseConfig,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["cryptopulse-status"] });
    },
  });

  // --- param form state ---
  const [symbol, setSymbol] = useState("");
  const [marginUsdt, setMarginUsdt] = useState("");
  const [leverage, setLeverage] = useState("");
  const [stopPct, setStopPct] = useState(""); // displayed as %
  const [takePct, setTakePct] = useState(""); // displayed as %
  const [pollSec, setPollSec] = useState("");
  const [paramsDirty, setParamsDirty] = useState(false);

  // Sync form from server data (only when not dirty so user edits aren't clobbered)
  useEffect(() => {
    if (!statusQ.data || paramsDirty) return;
    const s = statusQ.data;
    setSymbol(s.symbol);
    setMarginUsdt(String(s.margin_usdt));
    setLeverage(String(s.leverage));
    setStopPct(String(+(s.stop_pct * 100).toFixed(4)));
    setTakePct(String(+(s.take_pct * 100).toFixed(4)));
    setPollSec(String(s.poll_sec));
  }, [statusQ.data, paramsDirty]);

  function handleParamChange(setter: (v: string) => void) {
    return (e: React.ChangeEvent<HTMLInputElement>) => {
      setter(e.target.value);
      setParamsDirty(true);
    };
  }

  function handleSaveParams() {
    cfg.mutate(
      {
        symbol: symbol.trim() || undefined,
        margin_usdt: marginUsdt !== "" ? Number(marginUsdt) : undefined,
        leverage: leverage !== "" ? Number(leverage) : undefined,
        stop_pct: stopPct !== "" ? Number(stopPct) / 100 : undefined,
        take_pct: takePct !== "" ? Number(takePct) / 100 : undefined,
        poll_sec: pollSec !== "" ? Number(pollSec) : undefined,
      },
      {
        onSuccess: () => {
          setParamsDirty(false);
        },
      },
    );
  }

  if (statusQ.isLoading) return <div className="text-muted">載入中…</div>;
  if (statusQ.isError) {
    return (
      <div className="text-danger text-sm">
        無法載入 CryptoPulse：{(statusQ.error as Error).message}
      </div>
    );
  }

  const s = statusQ.data!;

  return (
    <div className="max-w-4xl mx-auto space-y-5">
      <div>
        <h1 className="text-2xl font-semibold">CryptoPulse Agent</h1>
        {cfg.isError && (
          <div className="mt-2 p-2 rounded-md bg-danger/15 text-danger text-sm">
            {(cfg.error as Error).message}
          </div>
        )}
        <p className="text-sm text-muted mt-1">
          合約趨勢策略（15m EMA 金叉 + RSI 過濾），與網格策略獨立；啟停／乾跑／暫停狀態存於資料庫表{" "}
          <code className="font-mono text-xs bg-bg px-1 rounded">{s.state_table}</code>
          {s.state_updated_at != null && s.state_updated_at !== "" && (
            <>
              ，最近更新{" "}
              <span className="font-mono text-xs">{formatStateTime(s.state_updated_at)}</span>
            </>
          )}
        </p>
      </div>

      {/* 執行控制 */}
      <Card>
        <CardHeader>
          <CardTitle>執行控制</CardTitle>
        </CardHeader>
        <CardBody className="space-y-4">
          <div className="flex flex-wrap items-center gap-3">
            <Badge tone={s.task_running ? "success" : "neutral"}>
              {s.task_running ? "背景迴圈運行中" : "背景迴圈未運行"}
            </Badge>
            <Badge tone={s.enabled ? "accent" : "neutral"}>
              {s.enabled ? "已啟用" : "已關閉"}
            </Badge>
            {s.paused && <Badge tone="warn">暫停輪詢</Badge>}
            {s.dry_run && <Badge tone="accent">乾跑（僅訊號）</Badge>}
          </div>
          <p className="text-xs text-muted">
            上次掃描：
            <span className="font-mono">
              {s.last_polled_at ? formatTime(s.last_polled_at) : "尚未掃描"}
            </span>
          </p>

          <div className="flex flex-wrap gap-2">
            <Button
              size="sm"
              variant={s.enabled ? "secondary" : "primary"}
              disabled={cfg.isPending}
              onClick={() => cfg.mutate({ enabled: !s.enabled })}
            >
              {s.enabled ? "關閉 Agent" : "啟用 Agent"}
            </Button>
            <Button
              size="sm"
              variant="outline"
              disabled={cfg.isPending || !s.enabled}
              onClick={() => cfg.mutate({ paused: !s.paused })}
            >
              {s.paused ? "恢復輪詢" : "暫停輪詢"}
            </Button>
            <Button
              size="sm"
              variant="outline"
              disabled={cfg.isPending || !s.enabled}
              onClick={() => cfg.mutate({ dry_run: !s.dry_run })}
            >
              {s.dry_run ? "改為實際下單（關閉乾跑）" : "改為乾跑（僅訊號）"}
            </Button>
          </div>
          <p className="text-xs text-muted">
            關閉乾跑且非模擬時需要有效 Binance API Key 與合約權限；名義可能因交易所最小單而抬升。
          </p>
        </CardBody>
      </Card>

      {/* 參數 */}
      <Card>
        <CardHeader>
          <CardTitle>參數</CardTitle>
        </CardHeader>
        <CardBody className="space-y-4">
          {s.task_running && (
            <p className="text-xs text-warn">
              Agent 正在執行中，修改 symbol 或 poll_sec 將於下次輪詢生效。
            </p>
          )}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm">
            {/* 交易對 */}
            <label className="flex flex-col gap-1">
              <span className="text-muted text-xs">交易對（symbol）</span>
              <input
                type="text"
                className="rounded-md border border-border bg-bg px-3 py-1.5 text-sm font-mono focus:outline-none focus:ring-1 focus:ring-accent"
                value={symbol}
                onChange={handleParamChange(setSymbol)}
              />
            </label>

            {/* 保證金 */}
            <label className="flex flex-col gap-1">
              <span className="text-muted text-xs">保證金 USDT（margin_usdt）</span>
              <input
                type="number"
                min={0.01}
                step={1}
                className="rounded-md border border-border bg-bg px-3 py-1.5 text-sm focus:outline-none focus:ring-1 focus:ring-accent"
                value={marginUsdt}
                onChange={handleParamChange(setMarginUsdt)}
              />
            </label>

            {/* 槓桿 */}
            <label className="flex flex-col gap-1">
              <span className="text-muted text-xs">槓桿（leverage，1–125）</span>
              <input
                type="number"
                min={1}
                max={125}
                step={1}
                className="rounded-md border border-border bg-bg px-3 py-1.5 text-sm focus:outline-none focus:ring-1 focus:ring-accent"
                value={leverage}
                onChange={handleParamChange(setLeverage)}
              />
            </label>

            {/* 止損 */}
            <label className="flex flex-col gap-1">
              <span className="text-muted text-xs">止損 %（stop_pct，如 2 代表 2%）</span>
              <input
                type="number"
                min={0.01}
                max={99}
                step={0.1}
                className="rounded-md border border-border bg-bg px-3 py-1.5 text-sm focus:outline-none focus:ring-1 focus:ring-accent"
                value={stopPct}
                onChange={handleParamChange(setStopPct)}
              />
            </label>

            {/* 止盈 */}
            <label className="flex flex-col gap-1">
              <span className="text-muted text-xs">止盈 %（take_pct，如 6 代表 6%）</span>
              <input
                type="number"
                min={0.01}
                step={0.1}
                className="rounded-md border border-border bg-bg px-3 py-1.5 text-sm focus:outline-none focus:ring-1 focus:ring-accent"
                value={takePct}
                onChange={handleParamChange(setTakePct)}
              />
            </label>

            {/* 輪詢間隔 */}
            <label className="flex flex-col gap-1">
              <span className="text-muted text-xs">輪詢間隔秒（poll_sec，5–3600）</span>
              <input
                type="number"
                min={5}
                max={3600}
                step={1}
                className="rounded-md border border-border bg-bg px-3 py-1.5 text-sm focus:outline-none focus:ring-1 focus:ring-accent"
                value={pollSec}
                onChange={handleParamChange(setPollSec)}
              />
            </label>

            {/* 唯讀：API 已配置 */}
            <div className="flex flex-col gap-1">
              <span className="text-muted text-xs">API 已配置</span>
              <span className={cn(
                "px-3 py-1.5 text-sm",
                !s.live_credentials_configured && !s.dry_run && "text-amber-600 dark:text-amber-400",
              )}>
                {s.live_credentials_configured ? "是" : "否"}
              </span>
            </div>

            {/* 唯讀：Telegram */}
            <div className="flex flex-col gap-1">
              <span className="text-muted text-xs">Telegram</span>
              <span className="px-3 py-1.5 text-sm">
                {s.telegram_configured ? "已設定" : "未設定"}
              </span>
            </div>
          </div>

          <div className="flex items-center gap-3 pt-1">
            <Button
              size="sm"
              variant="primary"
              disabled={cfg.isPending || !paramsDirty}
              onClick={handleSaveParams}
            >
              {cfg.isPending ? "儲存中…" : "儲存參數"}
            </Button>
            {!paramsDirty && (
              <span className="text-xs text-muted">
                目前顯示：止損 {formatPct(s.stop_pct)}、止盈 {formatPct(s.take_pct)}
              </span>
            )}
          </div>
        </CardBody>
      </Card>

      {/* 收盤 / EMA / 標記 */}
      <Card>
        <CardHeader>
          <CardTitle>價格走勢</CardTitle>
          <p className="text-[11px] text-muted mt-1">
            每出現一根<strong>新的已收盤 15m K</strong>會寫入一筆訊號列（含未觸發金叉），再繪製收盤價、EMA20、EMA50；圓點為訊號列、箭頭為下單結果。
          </p>
        </CardHeader>
        <CardBody className="pt-0">
          <CryptoPulseChart
            logs={logsQ.data ?? []}
            quoteUnit={parseSymbolParts(s.symbol ?? "").quote || "USDT"}
          />
        </CardBody>
      </Card>

      {/* 事件紀錄 */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <div>
            <CardTitle>事件紀錄</CardTitle>
            <p className="text-[11px] text-muted mt-1">
              最新 100 筆；此表約每 10 秒向伺服器同步。<strong>訊號</strong>
              列只在<strong>又完成一根新的 15 分鐘 K</strong>
              時才會多一筆，兩筆之間隔幾分鐘～最多約 15 分鐘都正常。請對照上方「上次掃描」是否在更新（代表迴圈仍在跑）。
            </p>
          </div>
          <Button
            size="sm"
            variant="ghost"
            onClick={() => qc.invalidateQueries({ queryKey: ["cryptopulse-logs"] })}
          >
            重新整理
          </Button>
        </CardHeader>
        <CardBody className="p-0">
          {logsQ.isLoading && (
            <p className="text-muted text-sm p-4">載入紀錄…</p>
          )}
          {logsQ.isError && (
            <p className="text-danger text-sm p-4">
              無法載入：{(logsQ.error as Error).message}
            </p>
          )}
          {logsQ.data && logsQ.data.length === 0 && (
            <p className="text-muted text-sm p-4">
              尚無紀錄。啟用 Agent 後，訊號偵測、下單結果與系統事件會逐筆寫入此表。
            </p>
          )}
          {logsQ.data && logsQ.data.length > 0 && (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-border text-xs text-muted">
                    <th className="py-2 px-3 text-left font-medium">時間</th>
                    <th className="py-2 px-3 text-left font-medium">類型</th>
                    <th className="py-2 px-3 text-left font-medium">交易對</th>
                    <th className="py-2 px-3 text-left font-medium">詳情</th>
                    <th className="py-2 px-3 text-left font-medium">模式</th>
                  </tr>
                </thead>
                <tbody>
                  {logsQ.data.map((entry) => (
                    <LogRow key={entry.id} entry={entry} />
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardBody>
      </Card>
    </div>
  );
}
