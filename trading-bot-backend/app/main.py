"""FastAPI application entrypoint."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger

from app.api import protected_router, public_router
from app.config import settings
from app.db.session import dispose_engine, init_db
from app.risk import risk
from app.cryptopulse.runner import start_cryptopulse, stop_cryptopulse
from app.cryptopulse.state import load_cryptopulse_state
from app.services.market_data import market_hub
from app.strategies.manager import manager


@asynccontextmanager
async def lifespan(app: FastAPI):  # noqa: ANN001
    logger.info("Starting trading-bot backend…")
    await init_db()
    await risk.start()
    await load_cryptopulse_state(settings)
    await manager.restore_running()
    await start_cryptopulse()
    try:
        yield
    finally:
        logger.info("Shutting down…")
        await stop_cryptopulse()
        await manager.stop_all(liquidate=False, shutdown=True)
        await risk.stop()
        await market_hub.stop()
        await dispose_engine()


app = FastAPI(title="Binance Grid Bot", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(public_router)
app.include_router(protected_router)


@app.get("/")
async def root() -> dict:
    return {"name": "Binance Grid Bot", "version": "0.1.0"}
