import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.utils.token import TokenValidationError

from app.bot.handlers import common
from app.core.config import get_settings

logger = logging.getLogger(__name__)


def create_bot() -> Bot:
    settings = get_settings()
    return Bot(token=settings.telegram_bot_token, default=DefaultBotProperties(parse_mode="HTML"))


def is_bot_token_configured() -> bool:
    token = get_settings().telegram_bot_token.strip()
    return bool(token and ":" in token)


def create_bot_or_none() -> Bot | None:
    if not is_bot_token_configured():
        logger.warning("Telegram bot token is not configured; bot-dependent features are disabled.")
        return None

    try:
        return create_bot()
    except TokenValidationError:
        logger.warning("Telegram bot token format is invalid; bot-dependent features are disabled.")
        return None


def create_dispatcher() -> Dispatcher:
    dispatcher = Dispatcher(storage=MemoryStorage())
    dispatcher.include_router(common.router)
    return dispatcher
