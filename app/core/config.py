from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = Field(default="MonatTGbot", alias="APP_NAME")
    app_host: str = Field(default="0.0.0.0", alias="APP_HOST")
    app_port: int = Field(default=8000, alias="APP_PORT")
    app_debug: bool = Field(default=False, alias="APP_DEBUG")
    telegram_bot_token: str = Field(default="", alias="TELEGRAM_BOT_TOKEN")
    database_url: str = Field(
        default="postgresql+asyncpg://postgres:postgres@localhost:5432/monat_tg_bot",
        alias="DATABASE_URL",
    )
    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")
    default_timezone: str = Field(default="UTC", alias="DEFAULT_TIMEZONE")
    default_network: str = Field(default="mainnet", alias="DEFAULT_NETWORK")
    rpc_timeout_seconds: int = Field(default=10, alias="RPC_TIMEOUT_SECONDS")
    reference_rpc_url: str | None = Field(default=None, alias="REFERENCE_RPC_URL")
    staking_precompile_address: str = Field(
        default="0x0000000000000000000000000000000000001000",
        alias="STAKING_PRECOMPILE_ADDRESS",
    )
    worker_poll_seconds: int = Field(default=30, alias="WORKER_POLL_SECONDS")
    notification_poll_seconds: int = Field(default=10, alias="NOTIFICATION_POLL_SECONDS")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
