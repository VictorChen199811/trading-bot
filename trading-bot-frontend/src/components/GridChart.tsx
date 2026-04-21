import {
  LineStyle,
  LineType,
  createChart,
  type IChartApi,
  type ISeriesApi,
  type Time,
} from "lightweight-charts";
import { useEffect, useRef } from "react";
import type { Fill, GridLevel, PnLPoint } from "@/types";

interface Props {
  pnl: PnLPoint[];
  fills: Fill[];
  gridLevels: GridLevel[];
  lastPrice?: number;
  /** 右側價格軸顯示的報價資產，例如 USDT */
  priceUnit?: string;
  /** 網格上界（用於左側軸標籤） */
  upperPrice?: number;
  /** 網格下界（用於左側軸標籤） */
  lowerPrice?: number;
}

const MAX_MARKERS = 32;
const MAX_GRID_PRICE_LINES = 28;

const C = {
  panel: "#1a1d23",
  border: "#2a2e36",
  grid: "#2a2e36",
  muted: "#9ba3af",
  buy: "#00c087",
  sell: "#ff4d5f",
  priceLine: "#8b92a0",
  profit: "#f0b90b",
} as const;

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

function dedupeFillsBySecond(fills: Fill[]): Fill[] {
  const bySec = new Map<number, Fill>();
  for (const f of fills) {
    if (!f.created_at) continue;
    const t = Math.floor(new Date(f.created_at).getTime() / 1000);
    bySec.set(t, f);
  }
  return [...bySec.entries()].sort((a, b) => a[0] - b[0]).map(([, f]) => f);
}

/** 最近一組「時間上先買後賣」的成交，用於黃色連線 */
function lastBuyThenSellPair(fills: Fill[]): { buy: Fill; sell: Fill } | null {
  const sorted = [...fills]
    .filter((f) => f.created_at)
    .sort(
      (a, b) =>
        new Date(a.created_at!).getTime() - new Date(b.created_at!).getTime(),
    );
  let lastBuy: Fill | null = null;
  let pair: { buy: Fill; sell: Fill } | null = null;
  for (const f of sorted) {
    if (f.side === "buy") lastBuy = f;
    else if (f.side === "sell" && lastBuy) pair = { buy: lastBuy, sell: f };
  }
  return pair;
}

function pickGridLevelsForChart(levels: GridLevel[], center: number): GridLevel[] {
  const open = levels.filter((l) => l.state === "open");
  if (open.length <= MAX_GRID_PRICE_LINES) return open;
  const c = center > 0 ? center : open.reduce((s, l) => s + l.price, 0) / open.length;
  return [...open]
    .sort((a, b) => Math.abs(a.price - c) - Math.abs(b.price - c))
    .slice(0, MAX_GRID_PRICE_LINES)
    .sort((a, b) => a.price - b.price);
}

/** 與主圖 priceFormat（2 位小數）一致，用於合併「看起來同一價位」的掛單 */
function roundToChartPrice(p: number): number {
  return Math.round(p * 100) / 100;
}

/**
 * 多筆 open 網格價格在捨入到圖表刻度後可能相同，右側會重疊多個 Buy/Sell 標籤。
 * 合併為單一價格線，並在標題標示筆數。
 */
function mergeGridLevelsByDisplayPrice(
  levels: GridLevel[],
): { price: number; side: GridLevel["side"]; title: string }[] {
  const groups = new Map<string, GridLevel[]>();
  for (const lv of levels) {
    const r = roundToChartPrice(lv.price);
    const key = `${lv.side}:${r}`;
    const arr = groups.get(key);
    if (arr) arr.push(lv);
    else groups.set(key, [lv]);
  }
  return [...groups.values()].map((arr) => {
    const first = arr[0];
    const r = roundToChartPrice(first.price);
    const base = first.side === "buy" ? "Buy" : "Sell";
    const n = arr.length;
    const title = n > 1 ? `${base} ×${n}` : base;
    return { price: r, side: first.side, title };
  });
}

export function GridChart({
  pnl,
  fills,
  gridLevels,
  lastPrice,
  priceUnit = "USDT",
  upperPrice,
  lowerPrice,
}: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const priceSeriesRef = useRef<ISeriesApi<"Line"> | null>(null);
  const profitSeriesRef = useRef<ISeriesApi<"Line"> | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const chart = createChart(el, {
      autoSize: true,
      layout: {
        background: { color: C.panel },
        textColor: C.muted,
        fontFamily:
          "ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, Inter, sans-serif",
      },
      grid: {
        vertLines: { color: "rgba(42,46,54,0.35)" },
        horzLines: { color: C.grid },
      },
      crosshair: {
        vertLine: { color: "rgba(155,163,175,0.25)", labelBackgroundColor: C.border },
        horzLine: { color: "rgba(155,163,175,0.25)", labelBackgroundColor: C.border },
      },
      timeScale: {
        timeVisible: true,
        secondsVisible: false,
        borderColor: C.border,
      },
      rightPriceScale: {
        borderVisible: true,
        borderColor: C.border,
        scaleMargins: { top: 0.1, bottom: 0.1 },
      },
      localization: {
        priceFormatter: (p: number) =>
          Number.isFinite(p) ? `${formatAxisPrice(p)} ${priceUnit}` : "",
      },
    });

    chartRef.current = chart;

    const priceSeries = chart.addLineSeries({
      color: C.priceLine,
      lineWidth: 3,
      lineType: LineType.Curved,
      lineVisible: true,
      priceLineVisible: true,
      lastValueVisible: true,
      crosshairMarkerVisible: true,
      priceFormat: { type: "price", precision: 2, minMove: 0.01 },
    });
    priceSeriesRef.current = priceSeries;

    const profitSeries = chart.addLineSeries({
      color: C.profit,
      lineWidth: 1,
      lineStyle: LineStyle.Dotted,
      lineType: LineType.Simple,
      lineVisible: true,
      lastValueVisible: false,
      priceLineVisible: false,
      crosshairMarkerVisible: false,
      priceFormat: { type: "price", precision: 2, minMove: 0.01 },
    });
    profitSeriesRef.current = profitSeries;

    return () => {
      chart.remove();
      chartRef.current = null;
      priceSeriesRef.current = null;
      profitSeriesRef.current = null;
    };
  }, [priceUnit]);

  useEffect(() => {
    const series = priceSeriesRef.current;
    const profitSeries = profitSeriesRef.current;
    if (!series || !profitSeries) return;

    const data = pnl
      .filter((p) => p.created_at && p.price > 0)
      .map((p) => ({
        time: Math.floor(new Date(p.created_at!).getTime() / 1000) as Time,
        value: p.price,
      }))
      .sort((a, b) => (a.time as number) - (b.time as number));
    series.setData(data);

    const deduped = dedupeFillsBySecond(fills.filter((f) => f.created_at));
    const recent = deduped.slice(-MAX_MARKERS);

    series.setMarkers(
      recent.map((f) => ({
        time: Math.floor(new Date(f.created_at!).getTime() / 1000) as Time,
        position: f.side === "buy" ? ("belowBar" as const) : ("aboveBar" as const),
        color: f.side === "buy" ? C.buy : C.sell,
        shape: f.side === "buy" ? ("arrowUp" as const) : ("arrowDown" as const),
      })),
    );

    const pair = lastBuyThenSellPair(fills.filter((f) => f.created_at));
    if (pair) {
      const tb = Math.floor(new Date(pair.buy.created_at!).getTime() / 1000);
      let ts = Math.floor(new Date(pair.sell.created_at!).getTime() / 1000);
      if (ts <= tb) ts = tb + 1;
      profitSeries.setData([
        { time: tb as Time, value: pair.buy.price },
        { time: ts as Time, value: pair.sell.price },
      ]);
    } else {
      profitSeries.setData([]);
    }
  }, [pnl, fills]);

  const centerForGrid = lastPrice && lastPrice > 0 ? lastPrice : 0;
  const gridPickPreview = pickGridLevelsForChart(gridLevels, centerForGrid);
  const gridMergedPreview = mergeGridLevelsByDisplayPrice(gridPickPreview);

  useEffect(() => {
    const series = priceSeriesRef.current;
    if (!series) return;
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const anySeries = series as any;
    if (anySeries.__gridLines) {
      anySeries.__gridLines.forEach((l: unknown) => series.removePriceLine(l as never));
    }
    const center = lastPrice && lastPrice > 0 ? lastPrice : 0;
    const toDraw = pickGridLevelsForChart(gridLevels, center);
    const merged = mergeGridLevelsByDisplayPrice(toDraw);
    anySeries.__gridLines = merged.map((row) =>
      series.createPriceLine({
        price: row.price,
        color: row.side === "buy" ? C.buy : C.sell,
        lineWidth: 1,
        lineStyle: LineStyle.Solid,
        axisLabelVisible: true,
        title: row.title,
      }),
    );
    if (lastPrice && lastPrice > 0) {
      anySeries.__lastPrice?.applyOptions?.({ price: lastPrice });
    }
  }, [gridLevels, lastPrice]);

  const openGridCount = gridLevels.filter((l) => l.state === "open").length;
  const shownGridCount = gridPickPreview.length;
  const hiddenGridLineCount = Math.max(0, openGridCount - shownGridCount);

  const bandTop =
    upperPrice != null && Number.isFinite(upperPrice) ? formatAxisPrice(upperPrice) : "—";
  const bandBot =
    lowerPrice != null && Number.isFinite(lowerPrice) ? formatAxisPrice(lowerPrice) : "—";

  return (
    <div className="w-full rounded-xl border border-[#2a2e36] bg-[#1a1d23] overflow-hidden shadow-sm">
      <div className="flex items-center justify-between gap-4 px-4 pt-3 pb-2 border-b border-[#2a2e36]">
        <h3 className="text-base font-semibold text-white tracking-tight">
          網格交易{" "}
          <span className="text-[#9ba3af] font-normal text-sm">Grid trading</span>
        </h3>
        <div className="flex items-center gap-5 text-xs font-medium shrink-0">
          <span className="inline-flex items-center gap-2 text-[#00c087]">
            <span className="relative flex h-5 w-5 items-center justify-center rounded-full bg-[#00c087] shadow-sm">
              <span className="text-[9px] leading-none text-white translate-y-[-0.5px]">
                ▲
              </span>
            </span>
            Buy
          </span>
          <span className="inline-flex items-center gap-2 text-[#ff4d5f]">
            <span className="relative flex h-5 w-5 items-center justify-center rounded-full bg-[#ff4d5f] shadow-sm">
              <span className="text-[9px] leading-none text-white translate-y-[0.5px]">
                ▼
              </span>
            </span>
            Sell
          </span>
        </div>
      </div>

      {(hiddenGridLineCount > 0 || gridMergedPreview.length < gridPickPreview.length) && (
        <p className="text-[11px] text-[#9ba3af] px-4 pt-2">
          {hiddenGridLineCount > 0 && (
            <>
              為避免畫面過擠，僅顯示最接近現價的 {MAX_GRID_PRICE_LINES} 條網格線（其餘{" "}
              {hiddenGridLineCount} 條仍為有效掛單，見下方掛單表）。
            </>
          )}
          {gridMergedPreview.length < gridPickPreview.length && (
            <>
              {hiddenGridLineCount > 0 ? " " : ""}
              圖表價格軸以兩位小數顯示；多筆掛單捨入後若相同，右側會合併為一條線並以「Buy
              ×N／Sell ×N」標示筆數。
            </>
          )}
        </p>
      )}

      <div className="flex min-h-[400px]">
        <div className="flex w-[76px] shrink-0 flex-col items-center border-r border-[#2a2e36] py-3 px-1 text-center">
          <div className="text-[10px] leading-tight text-[#9ba3af] px-0.5">
            <div className="font-medium text-[#c5cad3]">Upper Price</div>
            <div className="mt-0.5 text-[9px] opacity-90">上界價格</div>
            <div className="mt-1 font-mono text-[10px] text-[#9ba3af] tabular-nums">
              {bandTop}
            </div>
          </div>
          <div className="relative my-2 flex flex-1 w-full min-h-[120px] justify-center">
            <div className="absolute top-0 bottom-0 w-px bg-[#2a2e36]" />
            <div
              className="absolute top-0 left-1/2 h-0 w-0 -translate-x-1/2 border-x-[4px] border-x-transparent border-b-[6px] border-b-[#9ba3af]"
              aria-hidden
            />
          </div>
          <div className="text-[10px] leading-tight text-[#9ba3af] px-0.5">
            <div className="font-medium text-[#c5cad3]">Lower Price</div>
            <div className="mt-0.5 text-[9px] opacity-90">下界價格</div>
            <div className="mt-1 font-mono text-[10px] text-[#9ba3af] tabular-nums">
              {bandBot}
            </div>
          </div>
        </div>

        <div ref={containerRef} className="h-[400px] min-w-0 flex-1" />
      </div>
    </div>
  );
}
