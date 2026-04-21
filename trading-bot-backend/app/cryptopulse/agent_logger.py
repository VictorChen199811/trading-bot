"""CryptoPulse: Telegram 推播 + 結構化事件寫入 DB。"""

from __future__ import annotations

from typing import TYPE_CHECKING

import httpx
from loguru import logger

from app.config import settings
from app.db.session import session_factory
from app.models.cryptopulse_log import CryptoPulseLog

if TYPE_CHECKING:
    from app.cryptopulse.contract_analyzer import CryptoPulseSignal
    from app.cryptopulse.contract_executor import EntryOutcome


async def notify_telegram(text: str) -> None:
    token = (settings.telegram_bot_token or "").strip()
    chat = (settings.telegram_chat_id or "").strip()
    if not token or not chat:
        return
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.post(
                url,
                json={"chat_id": chat, "text": text[:4000]},
            )
            if r.status_code >= 400:
                logger.warning("Telegram HTTP {}: {}", r.status_code, r.text[:200])
    except Exception as exc:  # noqa: BLE001
        logger.warning("Telegram send failed: {}", exc)


async def log_info(message: str) -> None:
    """記錄 Agent 啟停等系統事件。"""
    await _write(CryptoPulseLog(event_type="info", message=message))


async def log_signal(
    symbol: str,
    sig: "CryptoPulseSignal",
    dry_run: bool,
) -> None:
    """記錄訊號偵測結果（含所有指標值）。"""
    entry = CryptoPulseLog(
        event_type="signal",
        symbol=symbol,
        dry_run=dry_run,
        signal_detected=sig.signal,
        reason=sig.reason,
        close_price=sig.last_close,
        ema20=sig.ema20_curr,
        ema50=sig.ema50_curr,
        rsi14=sig.rsi14,
        message=(
            f"signal={sig.signal} reason={sig.reason} "
            f"close={sig.last_close:.4f} rsi={sig.rsi14}"
        ),
    )
    await _write(entry)


async def log_trade(
    symbol: str,
    outcome: "EntryOutcome",
    dry_run: bool,
) -> None:
    """記錄下單結果。"""
    entry = CryptoPulseLog(
        event_type="trade",
        symbol=symbol,
        dry_run=dry_run,
        trade_ok=outcome.ok,
        avg_entry=outcome.avg_entry,
        amount=outcome.amount,
        bumped_min_notional=outcome.bumped_min_notional,
        message=(
            f"ok={outcome.ok} msg={outcome.message} "
            f"avg={outcome.avg_entry} bumped={outcome.bumped_min_notional}"
        ),
    )
    await _write(entry)


async def log_error(message: str, symbol: str | None = None) -> None:
    """記錄迴圈例外錯誤。"""
    await _write(CryptoPulseLog(event_type="error", symbol=symbol, message=message))


async def _write(entry: CryptoPulseLog) -> None:
    try:
        async with session_factory() as session:
            session.add(entry)
            await session.commit()
    except Exception as exc:  # noqa: BLE001
        logger.warning("CryptoPulse log DB write failed: {}", exc)
