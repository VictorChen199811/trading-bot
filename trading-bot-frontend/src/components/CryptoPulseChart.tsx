import {
  CrosshairMode,
  LineStyle,
  LineType,
  createChart,
  type IChartApi,
  type ISeriesApi,
  type Time,
  type SeriesMarker,
} from "lightweight-charts";
import { useEffect, useMemo, useRef } from "react";
import type { CryptoPulseLogEntry } from "@/types";

/** 對齊 TradingView / 行動版常見配色：淺線＋軸上彩色 last 標籤 */
const C = {
  panel: "#131722",
  border: "#363a45",
  grid: "rgba(42, 46, 57, 0.5)",
  muted: "#b2b5be",
  close: "#d1d4dc",
  ema20: "#2196f3",
  ema50: "#9c27b0",
  signalOn: "#26a69a",
  /** 未觸發：附圖為淺灰圓點 */
  signalOff: "#b8bcc4",
  tradeOk: "#26a69a",
  tradeFail: "#ef5350",
} as const;

const MAX_MARKERS = 48;

function formatAxisPrice(p: number): string {
  if (!Number.isFinite(p)) return "";
  const a = Math.abs(p);
  if (a >= 1000) {
    return p.toLocaleString("en-US", {
      maximumFractionDigits: 2,
      minimumFractionDigits: 2,
    });
  }
  if (a >= 1) return p.toFixed(4);
  return p.toFixed(6);
}

function toSec(iso: string | null): number | null {
  if (!iso) return null;
  const ms = new Date(iso).getTime();
  if (Number.isNaN(ms)) return null;
  return Math.floor(ms / 1000);
}

/** 同一秒只留一筆，時間遞增；必要時序遞增 1 秒避免 v5 報錯 */
function buildAscendingTimes(baseTimes: number[]): number[] {
  let last = 0;
  return baseTimes.map((t) => {
    const next = t <= last ? last + 1 : t;
    last = next;
    return next;
  });
}

export interface CryptoPulseChartProps {
  logs: CryptoPulseLogEntry[];
  /** 右軸報價幣別 */
  quoteUnit?: string;
}

export function CryptoPulseChart({ logs, quoteUnit = "USDT" }: CryptoPulseChartProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const closeRef = useRef<ISeriesApi<"Line"> | null>(null);
  const ema20Ref = useRef<ISeriesApi<"Line"> | null>(null);
  const ema50Ref = useRef<ISeriesApi<"Line"> | null>(null);

  const prepared = useMemo(() => {
    const sorted = [...logs].sort((a, b) => {
      const ta = a.created_at ? new Date(a.created_at).getTime() : 0;
      const tb = b.created_at ? new Date(b.created_at).getTime() : 0;
      return ta - tb;
    });

    type Pt = {
      logId: number;
      sec: number;
      close: number;
      ema20?: number;
      ema50?: number;
    };
    const rawPoints: Pt[] = [];

    for (const e of sorted) {
      if (e.event_type !== "signal") continue;
      if (e.close_price == null || !Number.isFinite(e.close_price) || e.close_price <= 0) {
        continue;
      }
      const sec = toSec(e.created_at);
      if (sec == null) continue;
      rawPoints.push({
        logId: e.id,
        sec,
        close: e.close_price,
        ema20: e.ema20 != null && Number.isFinite(e.ema20) ? e.ema20 : undefined,
        ema50: e.ema50 != null && Number.isFinite(e.ema50) ? e.ema50 : undefined,
      });
    }

    if (rawPoints.length === 0) {
      return {
        close: [] as { time: Time; value: number }[],
        ema20: [] as { time: Time; value: number }[],
        ema50: [] as { time: Time; value: number }[],
        markers: [] as SeriesMarker<Time>[],
      };
    }

    const secs = buildAscendingTimes(rawPoints.map((p) => p.sec));
    const close = rawPoints.map((p, i) => ({
      time: secs[i] as Time,
      value: p.close,
    }));
    const ema20: { time: Time; value: number }[] = [];
    const ema50: { time: Time; value: number }[] = [];
    rawPoints.forEach((p, i) => {
      const t = secs[i] as Time;
      if (p.ema20 != null) ema20.push({ time: t, value: p.ema20 });
      if (p.ema50 != null) ema50.push({ time: t, value: p.ema50 });
    });

    // 僅單點時 lightweight-charts 折線常畫不出線段，複製鄰近時間一點僅供顯示。
    if (close.length === 1) {
      const t0 = close[0].time as number;
      const t1 = (t0 + 1) as Time;
      close.push({ time: t1, value: close[0].value });
      if (ema20.length === 1) {
        ema20.push({ time: t1, value: ema20[0].value });
      }
      if (ema50.length === 1) {
        ema50.push({ time: t1, value: ema50[0].value });
      }
    }

    const idToTime = new Map<number, Time>();
    rawPoints.forEach((p, i) => {
      idToTime.set(p.logId, secs[i] as Time);
    });

    const markers: SeriesMarker<Time>[] = [];
    sorted.forEach((e) => {
      if (e.event_type === "signal") {
        return;
      } else if (e.event_type === "trade") {
        const sec = toSec(e.created_at);
        if (sec == null) return;
        if (
          e.avg_entry == null ||
          !Number.isFinite(e.avg_entry) ||
          e.avg_entry <= 0
        ) {
          return;
        }
        const t = sec as Time;
        markers.push({
          time: t,
          position: e.trade_ok ? "belowBar" : "aboveBar",
          color: e.trade_ok ? C.tradeOk : C.tradeFail,
          shape: e.trade_ok ? "arrowUp" : "arrowDown",
          text: e.trade_ok ? "成交" : "失敗",
        });
      }
    });

    markers.sort((a, b) => (a.time as number) - (b.time as number));
    const capped = markers.slice(-MAX_MARKERS);

    return { close, ema20, ema50, markers: capped };
  }, [logs]);

  const closePointCount = prepared.close.length;

  // 須在「有資料且 container 已掛載」時建立圖表；僅依賴 quoteUnit 會在 logs 晚到時永遠不建圖。
  useEffect(() => {
    const el = containerRef.current;
    if (!el || closePointCount === 0) return;

    const chart = createChart(el, {
      autoSize: true,
      layout: {
        background: { color: C.panel },
        textColor: C.muted,
        fontFamily:
          "-apple-system, BlinkMacSystemFont, 'Trebuchet MS', Roboto, Ubuntu, sans-serif",
        attributionLogo: true,
      },
      grid: {
        vertLines: { color: "rgba(42,46,57,0.35)", style: LineStyle.Solid },
        horzLines: { color: C.grid, style: LineStyle.Solid },
      },
      crosshair: {
        mode: CrosshairMode.Magnet,
        vertLine: {
          color: "rgba(178, 181, 190, 0.3)",
          labelBackgroundColor: C.border,
          width: 1,
        },
        horzLine: {
          color: "rgba(178, 181, 190, 0.3)",
          labelBackgroundColor: C.border,
          width: 1,
        },
      },
      timeScale: {
        timeVisible: true,
        secondsVisible: false,
        borderColor: C.border,
      },
      rightPriceScale: {
        borderVisible: true,
        borderColor: C.border,
        scaleMargins: { top: 0.08, bottom: 0.12 },
      },
      localization: {
        priceFormatter: (p: number) =>
          Number.isFinite(p) ? `${formatAxisPrice(p)} ${quoteUnit}` : "",
      },
    });

    chartRef.current = chart;

    const fmt = { type: "price" as const, precision: 2, minMove: 0.01 };
    // 後加的線在上層：先畫 EMA，收盤線最上層（貼近 TradingView 疊加順序）
    const ema50Series = chart.addLineSeries({
      color: C.ema50,
      lineWidth: 2,
      lineStyle: LineStyle.Dotted,
      lineType: LineType.Simple,
      title: "EMA50",
      priceFormat: fmt,
      lastValueVisible: true,
      priceLineVisible: true,
      priceLineWidth: 1,
      priceLineStyle: LineStyle.Dashed,
      priceLineColor: C.ema50,
    });
    const ema20Series = chart.addLineSeries({
      color: C.ema20,
      lineWidth: 2,
      lineStyle: LineStyle.Solid,
      lineType: LineType.Simple,
      title: "EMA20",
      priceFormat: fmt,
      lastValueVisible: true,
      priceLineVisible: true,
      priceLineWidth: 1,
      priceLineStyle: LineStyle.Dashed,
      priceLineColor: C.ema20,
    });
    const closeSeries = chart.addLineSeries({
      color: C.close,
      lineWidth: 2,
      lineStyle: LineStyle.Solid,
      lineType: LineType.Simple,
      title: "收盤",
      priceFormat: fmt,
      lastValueVisible: true,
      priceLineVisible: true,
      priceLineWidth: 1,
      priceLineStyle: LineStyle.Dashed,
      priceLineColor: C.close,
      crosshairMarkerBorderColor: C.close,
    });

    closeRef.current = closeSeries;
    ema20Ref.current = ema20Series;
    ema50Ref.current = ema50Series;

    return () => {
      chart.remove();
      chartRef.current = null;
      closeRef.current = null;
      ema20Ref.current = null;
      ema50Ref.current = null;
    };
  }, [quoteUnit, closePointCount]);

  useEffect(() => {
    const closeS = closeRef.current;
    const e20 = ema20Ref.current;
    const e50 = ema50Ref.current;
    if (!closeS || !e20 || !e50) return;

    closeS.setData(prepared.close);
    e20.setData(prepared.ema20);
    e50.setData(prepared.ema50);
    closeS.setMarkers(prepared.markers);

    const chart = chartRef.current;
    if (chart && prepared.close.length > 0) {
      chart.timeScale().fitContent();
    }
  }, [prepared]);

  const hasLineData = prepared.close.length > 0;

  return (
    <div className="w-full rounded-xl border border-[#363a45] bg-[#131722] overflow-hidden shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3 px-4 pt-3 pb-2 border-b border-[#363a45]">
        <h3 className="text-base font-semibold text-white tracking-tight">
          CryptoPulse 價格 / 指標
          <span className="text-[#b2b5be] font-normal text-sm ml-2">
            收盤 · EMA20 · EMA50
          </span>
        </h3>
        <div className="flex flex-wrap items-center gap-4 text-[11px] text-[#b2b5be]">
          <span>
            <span className="inline-block w-3 h-0.5 bg-[#d1d4dc] mr-1 align-middle" />
            收盤
          </span>
          <span>
            <span className="inline-block w-3 h-0.5 bg-[#2196f3] mr-1 align-middle" />
            EMA20
          </span>
          <span>
            <span className="inline-block w-3 border-t border-dotted border-[#9c27b0] w-4 mr-1 align-middle" />
            EMA50
          </span>
          <span className="text-[#26a69a]">▲ 成交</span>
        </div>
      </div>
      <div className="relative h-[360px] w-full min-w-0">
        {!hasLineData && (
          <div className="absolute inset-0 z-10 flex items-center justify-center px-4 text-center text-sm text-muted bg-[#131722]/90">
            尚無可用走勢點（需有「訊號」類型且含收盤價）。啟用 Agent 並待 15m K 更新後會顯示。
          </div>
        )}
        <div ref={containerRef} className="h-full w-full min-h-[200px]" />
      </div>
    </div>
  );
}
