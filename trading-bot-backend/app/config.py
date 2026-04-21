"""Application settings loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Binance API credentials
    binance_api_key: str = ""
    binance_api_secret: str = ""
    binance_env: Literal["mainnet", "testnet"] = "testnet"

    # Database
    database_url: str = "sqlite+aiosqlite:///./trading_bot.db"

    # Trading defaults (used mainly by paper simulator)
    default_taker_fee: float = 0.0004
    default_maker_fee: float = 0.0002
    default_slippage: float = 0.0001
    paper_initial_balance: float = 10_000.0

    # Risk
    global_kill_switch: bool = False
    max_daily_loss_pct: float = 0.05
    max_strategies: int = 20

    # Server
    host: str = "0.0.0.0"
    port: int = 8000
    log_level: str = "INFO"
    # Comma-separated list (avoids pydantic-settings JSON-decoding list fields from .env)
    cors_origins: str = Field(
        default="http://localhost:5173,http://localhost:3000",
    )

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_live_credentials_configured(self) -> bool:
        return bool(self.binance_api_key and self.binance_api_secret)

    # CryptoPulse Agent（合約趨勢；與網格策略獨立）
    cryptopulse_enabled: bool = False
    cryptopulse_dry_run: bool = True
    cryptopulse_symbol: str = "BTC/USDT:USDT"
    cryptopulse_margin_usdt: float = 10.0
    cryptopulse_leverage: int = 5
    cryptopulse_stop_pct: float = 0.02
    cryptopulse_take_pct: float = 0.06
    cryptopulse_poll_sec: float = 20.0
    cryptopulse_pnl_log_path: str = "data/cryptopulse_pnl.log"

    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    # Dashboard login (JWT). When all three are non-empty, /api/* REST requires
    # Bearer token; /api/ws accepts ?token=... WebSocket 無法穩定帶 Authorization。
    auth_jwt_secret: str = ""
    dashboard_username: str = ""
    dashboard_password: str = ""
    auth_token_expire_hours: int = Field(default=168, ge=1, le=8760)

    @property
    def auth_enabled(self) -> bool:
        return bool(
            (self.auth_jwt_secret or "").strip()
            and (self.dashboard_username or "").strip()
            and (self.dashboard_password or "").strip()
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
