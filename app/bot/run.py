import asyncio
import logging

from app.bot.factory import create_bot_or_none, create_dispatcher

logger = logging.getLogger(__name__)


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    bot = create_bot_or_none()
    if bot is None:
        logger.error("Telegram bot cannot start because TELEGRAM_BOT_TOKEN is missing or invalid.")
        return
    dispatcher = create_dispatcher()
    await dispatcher.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
