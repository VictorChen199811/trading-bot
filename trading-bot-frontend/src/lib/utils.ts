import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatNumber(v: number | null | undefined, digits = 2): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "-";
  return Number(v).toLocaleString(undefined, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

/** 數字後附單位；無效數值只顯示「-」。 */
export function formatWithUnit(
  v: number | null | undefined,
  unit: string,
  digits = 2,
): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "-";
  return `${formatNumber(v, digits)} ${unit}`;
}

/**
 * 從交易對解析基礎資產 / 報價資產。
 * 支援 `BTC/USDT` 與常見無斜線格式如 `BTCUSDT`。
 */
export function parseSymbolParts(symbol: string | undefined): {
  base: string;
  quote: string;
} {
  if (!symbol?.trim()) return { base: "—", quote: "USDT" };
  const s = symbol.trim();
  if (s.includes("/")) {
    const [b, q] = s.split("/").map((x) => x.trim());
    return { base: b || "—", quote: q || "USDT" };
  }
  const upper = s.toUpperCase();
  for (const quote of ["USDT", "USDC", "BUSD", "FDUSD", "TUSD"]) {
    if (upper.endsWith(quote)) {
      return { base: s.slice(0, -quote.length) || "—", quote };
    }
  }
  return { base: s, quote: "USDT" };
}

export function formatPct(v: number | null | undefined, digits = 2): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "-";
  return `${(v * 100).toFixed(digits)}%`;
}

export function formatTime(iso: string | null | undefined): string {
  if (!iso) return "-";
  return new Date(iso).toLocaleString();
}
