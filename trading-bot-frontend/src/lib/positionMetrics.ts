/**
 * 持倉指標（與後端 AdvancedGridStrategy.unrealized_pnl 一致）：
 * unrealized = (last_price - avg_entry) * base_balance
 * ⇒ avg_entry = last_price - unrealized / base_balance（多空皆成立，base_balance 可為負）
 */

const EPS = 1e-12;

export function positionAvgEntryPrice(
  lastPrice: number,
  unrealizedPnl: number,
  baseBalance: number,
): number | null {
  if (
    !Number.isFinite(lastPrice) ||
    !Number.isFinite(unrealizedPnl) ||
    !Number.isFinite(baseBalance)
  ) {
    return null;
  }
  if (Math.abs(baseBalance) < EPS) return null;
  const avg = lastPrice - unrealizedPnl / baseBalance;
  return Number.isFinite(avg) ? avg : null;
}

/** 未實現為負時回傳該負值（虧損）；否則 null（無浮虧可顯示）。 */
export function positionUnrealizedLoss(
  unrealizedPnl: number,
): number | null {
  if (!Number.isFinite(unrealizedPnl)) return null;
  if (unrealizedPnl >= 0) return null;
  return unrealizedPnl;
}
