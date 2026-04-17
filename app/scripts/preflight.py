from __future__ import annotations

import asyncio
import os
import shutil
import socket
from urllib.parse import urlparse

from app.bot.factory import is_bot_token_configured
from app.core.config import get_settings
from app.integrations.monad.rpc_client import MonadRpcClient


def _format_check(name: str, ok: bool, details: str) -> str:
    return f"[{'OK' if ok else 'WARN'}] {name}: {details}"


def _running_in_container() -> bool:
    return os.path.exists("/.dockerenv")


def _check_env_file() -> tuple[bool, str]:
    exists = os.path.exists(".env")
    if exists:
        return True, ".env found"
    if os.getenv("DATABASE_URL") or os.getenv("REDIS_URL") or os.getenv("TELEGRAM_BOT_TOKEN"):
        return True, "settings are loaded from environment variables"
    return False, ".env is missing; copy from .env.example"


def _check_docker() -> tuple[bool, str]:
    if _running_in_container():
        return True, "running inside a container; Docker CLI is not required here"
    docker_path = shutil.which("docker")
    if docker_path:
        return True, f"docker found at {docker_path}"
    return False, "docker is not in PATH"


def _check_bot_token() -> tuple[bool, str]:
    if is_bot_token_configured():
        return True, "TELEGRAM_BOT_TOKEN looks syntactically valid"
    return False, "TELEGRAM_BOT_TOKEN is missing or invalid"


def _check_database_host() -> tuple[bool, str]:
    settings = get_settings()
    parsed = urlparse(settings.database_url.replace("+asyncpg", ""))
    host = parsed.hostname or "localhost"
    port = parsed.port or 5432
    try:
        with socket.create_connection((host, port), timeout=2):
            return True, f"database host {host}:{port} is reachable"
    except OSError as exc:
        return False, f"database host {host}:{port} is not reachable: {exc}"


async def _check_reference_rpc() -> tuple[bool, str]:
    settings = get_settings()
    if not settings.reference_rpc_url:
        return False, "REFERENCE_RPC_URL is not set"
    try:
        client = MonadRpcClient(settings.reference_rpc_url)
        result = await client.call("eth_blockNumber")
        return True, f"REFERENCE_RPC_URL responds with block {result.result}"
    except Exception as exc:
        return False, f"REFERENCE_RPC_URL failed: {exc}"


async def main() -> None:
    checks: list[str] = []

    ok, details = _check_env_file()
    checks.append(_format_check(".env", ok, details))

    ok, details = _check_docker()
    checks.append(_format_check("Docker", ok, details))

    ok, details = _check_bot_token()
    checks.append(_format_check("Telegram token", ok, details))

    ok, details = _check_database_host()
    checks.append(_format_check("Database host", ok, details))

    ok, details = await _check_reference_rpc()
    checks.append(_format_check("Reference RPC", ok, details))

    print("\n".join(checks))


if __name__ == "__main__":
    asyncio.run(main())
