"""CryptoPulse 背景迴圈：每輪輪詢 15m 已收盤 K + 訊號；可 dry-run。"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from loguru import logger

from app.config import settings
from app.cryptopulse.agent_logger import (
    log_error,
    log_info,
    log_signal,
    log_trade,
    notify_telegram,
)
from app.cryptopulse.contract_analyzer import (
    MIN_CLOSES,
    evaluate_signal_from_closes,
    fetch_closes_with_fallback,
    futures_symbol_candidates,
    trim_incomplete_last_bar,
)
from app.cryptopulse.contract_executor import try_open_long_with_brackets
from app.cryptopulse.state import get_last_polled_at, get_state, set_last_polled_at
from app.exchanges.binance_futures import BinanceFuturesExchange

_cp_task: asyncio.Task | None = None


def is_task_running() -> bool:
    return _cp_task is not None and not _cp_task.done()


def _build_symbol_candidates(base_sym: str) -> list[str]:
    sym = base_sym.strip()
    out = [sym]
    for c in futures_symbol_candidates():
        if c not in out:
            out.append(c)
    return out


async def run_cryptopulse_loop() -> None:
    last_processed_open_ms = 0
    logger.info("CryptoPulse loop started")

    while True:
        st = get_state()
        await asyncio.sleep(st.poll_sec)
        try:
            st = get_state()
            if not st.enabled or st.paused:
                continue

            set_last_polled_at(datetime.now(timezone.utc))

            candidates = _build_symbol_candidates(st.symbol)
            used_sym, times, closes = await fetch_closes_with_fallback(candidates)
            times, closes = trim_incomplete_last_bar(times, closes)
            if len(closes) < MIN_CLOSES or not times:
                continue

            last_open = int(times[-1])
            if last_open <= last_processed_open_ms:
                continue

            sig = evaluate_signal_from_closes(closes)
            last_processed_open_ms = last_open

            # 每根「新的已收盤」15m K 都寫入一筆 signal（含未觸發），圖表與事件表才看得到掃描進度。
            st = get_state()
            dry = st.dry_run
            await log_signal(used_sym, sig, dry_run=dry)

            if not sig.signal:
                continue

            msg = (
                f"[SIGNAL] {used_sym} reason={sig.reason} "
                f"close={sig.last_close:.4f} rsi={sig.rsi14}"
            )
            logger.info(msg)
            await notify_telegram(msg)

            if dry:
                continue
            if not settings.is_live_credentials_configured:
                logger.warning("CryptoPulse: 非 dry-run 但未設定 API Key，略過下單")
                continue

            ex = BinanceFuturesExchange()
            await ex.connect()
            try:
                trade_sym = used_sym
                if not ex.market_exists(trade_sym):
                    trade_sym = next((c for c in candidates if ex.market_exists(c)), "")
                if not trade_sym:
                    logger.error("CryptoPulse: 無可用合約交易對")
                    continue

                st = get_state()
                outcome = await try_open_long_with_brackets(
                    ex,
                    trade_sym,
                    quote_margin_usdt=st.margin_usdt,
                    leverage=st.leverage,
                    stop_price_pct=st.stop_pct,
                    take_profit_pct=st.take_pct,
                )
                await log_trade(trade_sym, outcome, dry_run=dry)
                trade_msg = (
                    f"CryptoPulse trade ok={outcome.ok} msg={outcome.message} "
                    f"avg={outcome.avg_entry} bumped={outcome.bumped_min_notional}"
                )
                logger.info(trade_msg)
                await notify_telegram(trade_msg)
            finally:
                await ex.close()
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.exception("CryptoPulse loop error: {}", exc)
            await log_error(str(exc))


async def start_cryptopulse() -> None:
    global _cp_task
    st = get_state()
    if not st.enabled:
        return
    if _cp_task is not None and not _cp_task.done():
        return
    await log_info(
        f"task started poll_sec={st.poll_sec} "
        f"symbol={st.symbol.strip()} dry_run={st.dry_run}"
    )
    _cp_task = asyncio.create_task(run_cryptopulse_loop(), name="cryptopulse")


async def stop_cryptopulse() -> None:
    global _cp_task
    if _cp_task is None:
        return
    _cp_task.cancel()
    try:
        await _cp_task
    except asyncio.CancelledError:
        pass
    _cp_task = None
