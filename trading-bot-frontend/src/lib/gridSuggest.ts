/** 以參考價為中心，依區間半寬百分比推算網格上下界（對稱 ±rangePct%）。 */

export function suggestedGridBounds(
  mid: number,
  rangePct: number,
): { lower: number; upper: number } {
  if (!Number.isFinite(mid) || mid <= 0 || !Number.isFinite(rangePct) || rangePct <= 0) {
    return { lower: 0, upper: 0 };
  }
  const k = rangePct / 100;
  return {
    lower: mid * (1 - k),
    upper: mid * (1 + k),
  };
}

/** 依數量級決定字串精度，方便貼入表單。 */
export function formatPriceForInput(n: number): string {
  if (!Number.isFinite(n) || n <= 0) return "";
  if (n >= 10_000) return n.toFixed(2);
  if (n >= 100) return n.toFixed(2);
  if (n >= 1) return n.toFixed(4);
  return n.toFixed(8);
}
