"""Per-strategy async runner – wires strategy logic to exchange + DB + WS."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from loguru import logger
from sqlalchemy import select

from app.config import settings
from app.db.session import session_factory
from app.exchanges import ExchangeClient, OrderRequest, build_client
from app.exchanges.base import placed_order_qty
from app.exchanges.paper import PaperExchange
from app.models import Fill, GridLevel, Order, PnLSnapshot, Strategy, StrategyLog
from app.services.market_data import PriceTick, market_hub
from app.strategies.base import GridParams
from app.strategies.grid_advanced import AdvancedGridStrategy, GridLevelDef

LIVE_SEED_ORDER_PACE_SEC = 0.25
LIVE_ORDER_RATE_LIMIT_RETRY_MAX = 3
INSUFFICIENT_BALANCE_PATTERNS = (
    "insufficient balance",
    "margin is insufficient",
    "insufficient margin",
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _is_insufficient_balance_error(message: str) -> bool:
    text = (message or "").lower()
    return any(p in text for p in INSUFFICIENT_BALANCE_PATTERNS)


class StrategyRunner:
    """Runs a single strategy instance inside its own asyncio task."""

    def __init__(self, strategy_id: int) -> None:
        self.strategy_id = strategy_id
        self._task: asyncio.Task | None = None
        self._stop_flag = asyncio.Event()
        self._paused = asyncio.Event()
        self._paused.set()  # event set == not paused (running)
        self._hub_queue: asyncio.Queue[PriceTick] | None = None
        self._client: ExchangeClient | None = None
        self._strategy: AdvancedGridStrategy | None = None
        self._params: GridParams | None = None
        self._broadcaster = None  # lazy import to avoid cycles
        self._initial_equity: float = 0.0
        self._mode: str = "paper"
        self._market: str = "spot"
        self._symbol: str = ""
        self._shutdown_flag: bool = False

    # -------- lifecycle ------------------------------------------------

    async def start(self) -> None:
        if self._task is not None and not self._task.done():
            return
        self._shutdown_flag = False
        self._stop_flag.clear()
        self._task = asyncio.create_task(self._run(), name=f"strategy-{self.strategy_id}")

    async def pause(self) -> None:
        self._paused.clear()

    async def resume(self) -> None:
        self._paused.set()

    async def stop(self, liquidate: bool = False, *, shutdown: bool = False) -> None:
        self._shutdown_flag = shutdown
        self._stop_flag.set()
        if self._task is not None:
            try:
                await asyncio.wait_for(self._task, timeout=10)
            except asyncio.TimeoutError:
                self._task.cancel()
        if liquidate and self._client is not None and self._symbol:
            await self._liquidate()
        if self._client is not None:
            try:
                await self._client.close()
            except Exception:  # noqa: BLE001
                pass
        if self._hub_queue is not None:
            await market_hub.unsubscribe(self._market, self._symbol, self._hub_queue)

    # -------- main loop ----------------------------------------------------

    async def _run(self) -> None:
        try:
            await self._bootstrap()
            open_n = await self._count_open_grid_levels()
            if open_n > 0 and self._mode == "paper":
                await self._hydrate_paper_from_db()
            elif open_n > 0:
                await self._hydrate_strategy_engine_from_db()
            else:
                await self._seed_orders()
            ref_price = await self._reference_price_for_equity()
            if self._strategy is not None:
                self._initial_equity = (
                    await self._client.get_balance() + self._strategy.unrealized_pnl(ref_price)
                )
            else:
                self._initial_equity = await self._client.get_balance()
            await self._main_loop()
        except asyncio.CancelledError:
            logger.info("Strategy {} cancelled", self.strategy_id)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Strategy {} crashed", self.strategy_id)
            await self._update_status("error", error=str(exc))
            await self._log("ERROR", f"Strategy crashed: {exc}")
        finally:
            if not self._shutdown_flag:
                await self._update_status("stopped")
            else:
                logger.info(
                    "Strategy {} stopped for app shutdown — DB status kept for restart",
                    self.strategy_id,
                )
            await self._broadcast("strategy.update", {"id": self.strategy_id})

    async def _bootstrap(self) -> None:
        async with session_factory() as session:
            strat = await session.get(Strategy, self.strategy_id)
            if strat is None:
                raise RuntimeError(f"Strategy {self.strategy_id} not found")
            self._mode = strat.mode
            self._market = strat.market
            self._symbol = strat.symbol
            params_dict = dict(strat.params or {})
            params_dict.setdefault("symbol", strat.symbol)
            params_dict.setdefault("market", strat.market)
            params_dict.setdefault("mode", strat.mode)
            self._params = GridParams.from_dict(params_dict)
            self._strategy = AdvancedGridStrategy(self._params)

            self._client = build_client(
                market=self._market,
                mode=self._mode,
                initial_balance=self._params.initial_balance,
            )
            await self._client.connect()
            if self._market == "futures" and self._params.leverage > 1:
                await self._client.set_leverage(self._symbol, self._params.leverage)

            strat.status = "running"
            if strat.started_at is None:
                strat.started_at = _utcnow()
            strat.last_error = None
            session.add(
                StrategyLog(strategy_id=self.strategy_id, level="INFO", message="Strategy started")
            )
            await session.commit()

        self._hub_queue = await market_hub.subscribe(self._market, self._symbol)

        await self._broadcast(
            "strategy.update",
            {"id": self.strategy_id, "status": "running"},
        )

    async def _count_open_grid_levels(self) -> int:
        async with session_factory() as session:
            q = select(GridLevel).where(
                GridLevel.strategy_id == self.strategy_id,
                GridLevel.state == "open",
            )
            rows = (await session.execute(q)).scalars().all()
            return len(rows)

    async def _reference_price_for_equity(self) -> float:
        assert self._params is not None
        async with session_factory() as session:
            strat = await session.get(Strategy, self.strategy_id)
            if strat is not None and strat.last_price and strat.last_price > 0:
                return float(strat.last_price)
        try:
            p = await market_hub.resolve_price(self._market, self._symbol)
            if p and p > 0:
                return float(p)
        except Exception as exc:  # noqa: BLE001
            logger.debug("reference price fallback: {}", exc)
        return float(self._params.lower_price + self._params.upper_price) / 2

    def _apply_strategy_snapshot_from_db(
        self, strat: Strategy, gl_rows: list[GridLevel]
    ) -> float:
        """Restore AdvancedGridStrategy state from ORM rows; returns reference last_price."""
        assert self._strategy and self._params
        last_price = (
            float(strat.last_price)
            if strat.last_price and strat.last_price > 0
            else (self._params.lower_price + self._params.upper_price) / 2
        )
        pos = float(strat.base_balance)
        unreal = float(strat.unrealized_pnl)
        realized = float(strat.realized_pnl)

        if abs(pos) < 1e-12:
            avg_entry = 0.0
        else:
            avg_entry = last_price - unreal / pos

        self._strategy.build_levels()
        self._strategy.state.position = pos
        self._strategy.state.realized_pnl = realized
        self._strategy.state.avg_entry = avg_entry
        self._strategy.state.fills = int(strat.fills_count)

        self._strategy.state.levels = {}
        for gl in gl_rows:
            k = round(gl.price, 10)
            self._strategy.state.levels[k] = GridLevelDef(
                price=gl.price,
                side=gl.side,  # type: ignore[arg-type]
                size=gl.size,
            )
        return last_price

    async def _hydrate_strategy_engine_from_db(self) -> None:
        """Live 模式：僅還原策略引擎狀態，不向交易所重複掛單。"""
        assert self._strategy and self._params
        async with session_factory() as session:
            strat = await session.get(Strategy, self.strategy_id)
            if strat is None:
                await self._seed_orders()
                return
            q = select(GridLevel).where(
                GridLevel.strategy_id == self.strategy_id,
                GridLevel.state == "open",
            )
            gl_rows = list((await session.execute(q)).scalars().all())

        if not gl_rows:
            await self._seed_orders()
            return

        self._apply_strategy_snapshot_from_db(strat, gl_rows)
        await self._log(
            "WARNING",
            "即時模式有資料庫掛單紀錄；重啟後不重新下單以避免重複。請確認交易所實際持倉與掛單。",
        )

    async def _hydrate_paper_from_db(self) -> None:
        assert self._strategy and self._client and self._params
        if not isinstance(self._client, PaperExchange):
            await self._seed_orders()
            return

        paper = self._client
        async with session_factory() as session:
            strat = await session.get(Strategy, self.strategy_id)
            if strat is None:
                await self._seed_orders()
                return
            q = select(GridLevel).where(
                GridLevel.strategy_id == self.strategy_id,
                GridLevel.state == "open",
            )
            gl_rows = list((await session.execute(q)).scalars().all())

        if not gl_rows:
            await self._seed_orders()
            return

        unreal = float(strat.unrealized_pnl)
        last_price = self._apply_strategy_snapshot_from_db(strat, gl_rows)

        paper.quote_balance = max(0.0, float(strat.virtual_balance) - unreal)
        paper.base_balance = float(strat.base_balance)
        paper.avg_entry = self._strategy.state.avg_entry
        paper._last_price[self._symbol] = last_price

        for gl in gl_rows:
            oid = (gl.exchange_order_id or "").strip()
            if not oid:
                continue
            async with session_factory() as session:
                qo = select(Order).where(
                    Order.strategy_id == self.strategy_id,
                    Order.exchange_order_id == gl.exchange_order_id,
                )
                order = (await session.execute(qo)).scalar_one_or_none()
            rem = float(gl.size)
            if order is not None:
                rem = max(0.0, float(order.quantity) - float(order.filled))
            if rem <= 0:
                continue
            req = OrderRequest(
                symbol=self._symbol,
                side=gl.side,  # type: ignore[arg-type]
                type="limit",
                price=gl.price,
                quantity=rem,
            )
            paper.restore_pending_order(oid, req, rem)

        await self._log(
            "INFO",
            f"從資料庫還原模擬盤 {len(gl_rows)} 筆掛單（重啟後不重新掛單）",
        )

    async def _seed_orders(self) -> None:
        assert self._strategy and self._client and self._params
        levels = self._strategy.build_levels()
        levels_to_place = sorted(levels, key=lambda lv: lv.price, reverse=True)
        if not levels:
            msg = "網格未產生任何初始掛單價位（請檢查方向、價格區間與 grid_count）"
            await self._log("ERROR", msg)
            raise RuntimeError(msg)

        placed = 0
        last_exc: str | None = None
        insufficient_balance_hit = False
        async with session_factory() as session:
            strat = await session.get(Strategy, self.strategy_id)
            assert strat is not None
            for lv in levels_to_place:
                req = OrderRequest(
                    symbol=self._symbol,
                    side=lv.side,
                    type="limit",
                    price=lv.price,
                    quantity=lv.size,
                )
                retry_n = 0
                try:
                    while True:
                        try:
                            result = await self._client.place_order(req)
                            break
                        except Exception as exc:  # noqa: BLE001
                            msg = str(exc)
                            is_rate_limited = '"code":-1015' in msg or "Too many new orders" in msg
                            if (
                                self._mode == "live"
                                and is_rate_limited
                                and retry_n < LIVE_ORDER_RATE_LIMIT_RETRY_MAX
                            ):
                                retry_n += 1
                                backoff = min(12, 3 * retry_n)
                                await self._log(
                                    "WARNING",
                                    f"觸發交易所下單速率限制，{backoff}s 後重試 ({retry_n}/{LIVE_ORDER_RATE_LIMIT_RETRY_MAX})",
                                )
                                await asyncio.sleep(backoff)
                                continue
                            raise
                except Exception as exc:  # noqa: BLE001
                    last_exc = str(exc)[:400]
                    logger.warning("seed place_order failed: {}", exc)
                    await self._log("WARNING", f"掛單失敗 {lv.side} @ {lv.price}: {last_exc}")
                    if self._mode == "live" and _is_insufficient_balance_error(last_exc):
                        insufficient_balance_hit = True
                        await self._log(
                            "ERROR",
                            "檢測到餘額不足，停止後續初始掛單。請調低 quote_per_grid / grid_count，或補足資金後重試。",
                        )
                        break
                    if self._mode == "live":
                        await asyncio.sleep(LIVE_SEED_ORDER_PACE_SEC)
                    continue
                if result.status in ("rejected", "cancelled"):
                    raw = result.raw or {}
                    last_exc = str(raw.get("msg") or raw)[:400]
                    await self._log(
                        "WARNING",
                        f"掛單被拒 {lv.side} @ {lv.price}: status={result.status} {last_exc}",
                    )
                    if self._mode == "live" and _is_insufficient_balance_error(last_exc):
                        insufficient_balance_hit = True
                        await self._log(
                            "ERROR",
                            "檢測到餘額不足，停止後續初始掛單。請調低 quote_per_grid / grid_count，或補足資金後重試。",
                        )
                        break
                    if self._mode == "live":
                        await asyncio.sleep(LIVE_SEED_ORDER_PACE_SEC)
                    continue
                q_exec = placed_order_qty(result, lv.size)
                session.add(
                    GridLevel(
                        strategy_id=self.strategy_id,
                        price=lv.price,
                        side=lv.side,
                        size=q_exec,
                        state="open",
                        exchange_order_id=result.exchange_order_id,
                    )
                )
                session.add(
                    Order(
                        strategy_id=self.strategy_id,
                        exchange_order_id=result.exchange_order_id,
                        symbol=self._symbol,
                        side=lv.side,
                        type="limit",
                        price=lv.price,
                        quantity=q_exec,
                        mode=self._mode,
                        status=result.status,
                    )
                )
                placed += 1
                if self._mode == "live":
                    await asyncio.sleep(LIVE_SEED_ORDER_PACE_SEC)
            await session.commit()

        if placed == 0:
            if insufficient_balance_hit:
                hint = (
                    "可用資金不足。請降低 quote_per_grid、降低 grid_count、"
                    "或改用 paper/補足可用餘額後再啟動。"
                )
            else:
                hint = (
                    last_exc
                    or "請檢查 API 權限、合約帳戶是否開通、最小下單量/名義價值、雙向持倉(positionSide)等。"
                )
            msg = f"初始掛單全部失敗（0/{len(levels)}）。{hint}"
            await self._log("ERROR", msg)
            raise RuntimeError(msg)
        if placed < len(levels):
            await self._log(
                "WARNING",
                f"初始掛單僅部分成功: {placed}/{len(levels)}，請檢查餘額與最小名義。",
            )

    async def _main_loop(self) -> None:
        assert self._hub_queue is not None and self._client is not None and self._strategy is not None
        heartbeat = 0
        last_snapshot = datetime.now(timezone.utc)
        while not self._stop_flag.is_set():
            # honour pause
            await self._paused.wait()
            if settings.global_kill_switch:
                await self._log("WARNING", "Global kill switch active – pausing")
                await asyncio.sleep(2)
                continue
            try:
                tick = await asyncio.wait_for(self._hub_queue.get(), timeout=5)
            except asyncio.TimeoutError:
                heartbeat += 1
                if heartbeat % 6 == 0:
                    await self._broadcast(
                        "strategy.heartbeat", {"id": self.strategy_id}
                    )
                continue

            # Feed price tick to exchange (paper simulates fills here)
            results = await self._client.on_price_tick(tick.symbol, tick.price)
            for r in results:
                if r.status == "filled":
                    await self._handle_fill(r.exchange_order_id, r.avg_price, r.filled_qty, r.fee)

            # For live exchanges, periodically reconcile open orders.
            if self._mode == "live" and heartbeat % 3 == 0:
                await self._reconcile_live_orders()

            # Strategy-level risk / dynamic shift signals
            actions = self._strategy.on_price(tick.price)
            for act in actions:
                if act.kind == "clear":
                    await self._log("WARNING", f"Clear triggered: {act.reason}")
                    await self._liquidate()
                    self._stop_flag.set()
                    break
                if act.kind == "shift" and act.new_bounds is not None:
                    await self._handle_shift(*act.new_bounds)

            # Trailing stop (equity based)
            equity = await self._client.get_balance() + self._strategy.unrealized_pnl(tick.price)
            trail = self._strategy.check_trailing(self._initial_equity, equity)
            if trail is not None:
                await self._log("WARNING", f"Trailing: {trail.reason}")
                await self._liquidate()
                self._stop_flag.set()
                break

            # Broadcast + snapshot
            await self._update_running_metrics(tick.price, equity)
            now = datetime.now(timezone.utc)
            if (now - last_snapshot).total_seconds() > 30:
                await self._persist_snapshot(tick.price, equity)
                last_snapshot = now

    # -------- event handlers ------------------------------------------

    async def _handle_fill(
        self, exchange_order_id: str, price: float, qty: float, fee: float
    ) -> None:
        assert self._strategy and self._client and self._params
        side: str | None = None
        async with session_factory() as session:
            q = select(GridLevel).where(GridLevel.exchange_order_id == exchange_order_id)
            level = (await session.execute(q)).scalar_one_or_none()
            if level is not None:
                level.state = "filled"
                level.filled_at = _utcnow()
                side = level.side

            q2 = select(Order).where(Order.exchange_order_id == exchange_order_id)
            order = (await session.execute(q2)).scalar_one_or_none()
            if order is not None:
                order.status = "filled"
                order.filled = qty
                side = side or order.side

            fill_row = Fill(
                strategy_id=self.strategy_id,
                order_id=order.id if order else None,
                symbol=self._symbol,
                side=side or "buy",
                price=price,
                quantity=qty,
                fee=fee,
                mode=self._mode,
            )
            session.add(fill_row)

            actions = self._strategy.on_fill(price, side or "buy", qty)
            for act in actions:
                if act.kind == "place" and act.level is not None:
                    req = OrderRequest(
                        symbol=self._symbol,
                        side=act.level.side,
                        type="limit",
                        price=act.level.price,
                        quantity=act.level.size,
                    )
                    try:
                        result = await self._client.place_order(req)
                    except Exception as exc:  # noqa: BLE001
                        logger.warning("counter place_order failed: {}", exc)
                        continue
                    q_cnt = placed_order_qty(result, act.level.size)
                    session.add(
                        GridLevel(
                            strategy_id=self.strategy_id,
                            price=act.level.price,
                            side=act.level.side,
                            size=q_cnt,
                            state="open",
                            exchange_order_id=result.exchange_order_id,
                        )
                    )
                    session.add(
                        Order(
                            strategy_id=self.strategy_id,
                            exchange_order_id=result.exchange_order_id,
                            symbol=self._symbol,
                            side=act.level.side,
                            type="limit",
                            price=act.level.price,
                            quantity=q_cnt,
                            mode=self._mode,
                            status=result.status,
                        )
                    )

            # bump counters on strategy row
            strat = await session.get(Strategy, self.strategy_id)
            if strat is not None:
                strat.fills_count += 1
                strat.realized_pnl = self._strategy.state.realized_pnl
            await session.commit()

        await self._broadcast(
            "order.filled",
            {
                "strategy_id": self.strategy_id,
                "price": price,
                "qty": qty,
                "side": side,
                "fee": fee,
            },
        )
        await self._log("INFO", f"Fill {side} {qty} @ {price}")

    async def _reconcile_live_orders(self) -> None:
        if self._client is None:
            return
        async with session_factory() as session:
            q = select(Order).where(
                Order.strategy_id == self.strategy_id, Order.status == "new"
            )
            open_orders = (await session.execute(q)).scalars().all()
            ids = [o.exchange_order_id for o in open_orders if o.exchange_order_id]
        if not ids:
            return
        try:
            results = await self._client.poll_fills(self._symbol, ids)
        except Exception as exc:  # noqa: BLE001
            logger.warning("poll_fills failed: {}", exc)
            return
        for r in results:
            if r.status == "filled":
                await self._handle_fill(
                    r.exchange_order_id, r.avg_price, r.filled_qty, r.fee
                )

    async def _handle_shift(self, new_lo: float, new_hi: float) -> None:
        assert self._client and self._params and self._strategy
        await self._log("INFO", f"Shift grid -> [{new_lo:.4f}, {new_hi:.4f}]")
        await self._client.cancel_all(self._symbol)
        async with session_factory() as session:
            q = select(GridLevel).where(
                GridLevel.strategy_id == self.strategy_id, GridLevel.state == "open"
            )
            for row in (await session.execute(q)).scalars().all():
                row.state = "cancelled"
            await session.commit()
        self._params.lower_price = new_lo
        self._params.upper_price = new_hi
        self._strategy = AdvancedGridStrategy(self._params)
        await self._seed_orders()

    async def _liquidate(self) -> None:
        assert self._client and self._strategy and self._params
        await self._client.cancel_all(self._symbol)
        # For paper we close via market order; for live we do the same but
        # only if we actually hold a position.
        pos = self._strategy.state.position
        if abs(pos) > 1e-10:
            req = OrderRequest(
                symbol=self._symbol,
                side="sell" if pos > 0 else "buy",
                type="market",
                quantity=abs(pos),
                reduce_only=(self._market == "futures"),
            )
            try:
                await self._client.place_order(req)
            except Exception as exc:  # noqa: BLE001
                logger.warning("liquidate failed: {}", exc)

    # -------- persistence & broadcasting --------------------------------

    async def _update_running_metrics(self, price: float, equity: float) -> None:
        async with session_factory() as session:
            strat = await session.get(Strategy, self.strategy_id)
            if strat is None:
                return
            strat.last_price = price
            if self._strategy is not None:
                strat.unrealized_pnl = self._strategy.unrealized_pnl(price)
                strat.base_balance = self._strategy.state.position
                strat.realized_pnl = self._strategy.state.realized_pnl
            strat.virtual_balance = equity
            await session.commit()
        await self._broadcast(
            "price.tick",
            {"strategy_id": self.strategy_id, "price": price, "equity": equity},
        )

    async def _persist_snapshot(self, price: float, equity: float) -> None:
        async with session_factory() as session:
            session.add(
                PnLSnapshot(
                    strategy_id=self.strategy_id,
                    realized_pnl=self._strategy.state.realized_pnl if self._strategy else 0,
                    unrealized_pnl=self._strategy.unrealized_pnl(price) if self._strategy else 0,
                    equity=equity,
                    price=price,
                )
            )
            await session.commit()

    async def _update_status(self, status: str, *, error: str | None = None) -> None:
        async with session_factory() as session:
            strat = await session.get(Strategy, self.strategy_id)
            if strat is None:
                return
            strat.status = status
            if status == "stopped":
                strat.stopped_at = _utcnow()
            if error is not None:
                strat.last_error = error[:500]
            await session.commit()

    async def _log(self, level: str, message: str) -> None:
        async with session_factory() as session:
            session.add(
                StrategyLog(strategy_id=self.strategy_id, level=level, message=message)
            )
            await session.commit()
        await self._broadcast(
            "log", {"strategy_id": self.strategy_id, "level": level, "message": message}
        )

    async def _broadcast(self, event: str, payload: dict) -> None:
        if self._broadcaster is None:
            from app.api.ws_hub import ws_hub  # lazy import

            self._broadcaster = ws_hub
        await self._broadcaster.broadcast(event, payload)
