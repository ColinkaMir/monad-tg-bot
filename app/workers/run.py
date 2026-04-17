from __future__ import annotations

import asyncio
import contextlib
import logging

from app.bot.factory import create_bot_or_none
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.notifications.telegram_sender import TelegramNotificationService
from app.services.monitor_dispatcher import MonitorDispatcher

logger = logging.getLogger(__name__)


async def monitor_loop() -> None:
    settings = get_settings()
    dispatcher = MonitorDispatcher()

    while True:
        try:
            async with SessionLocal() as session:
                results = await dispatcher.run_due_checks(session)
                if results:
                    logger.info("Processed %s due checks", len(results))
        except Exception:  # pragma: no cover - long-running process safety
            logger.exception("Monitor loop iteration failed")
        await asyncio.sleep(settings.worker_poll_seconds)


async def notification_loop() -> None:
    settings = get_settings()
    bot = create_bot_or_none()
    if bot is None:
        logger.warning("Notification loop is disabled because Telegram bot token is missing or invalid.")
        while True:
            await asyncio.sleep(settings.notification_poll_seconds)

    sender = TelegramNotificationService(bot)

    try:
        while True:
            try:
                async with SessionLocal() as session:
                    deliveries = await sender.deliver_pending_events(session)
                    if deliveries:
                        logger.info("Delivered %s event notifications", len(deliveries))
            except Exception:  # pragma: no cover - long-running process safety
                logger.exception("Notification loop iteration failed")
            await asyncio.sleep(settings.notification_poll_seconds)
    finally:
        await bot.session.close()


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    monitor_task = asyncio.create_task(monitor_loop(), name="monitor-loop")
    notification_task = asyncio.create_task(notification_loop(), name="notification-loop")

    try:
        await asyncio.gather(monitor_task, notification_task)
    finally:
        for task in (monitor_task, notification_task):
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task


if __name__ == "__main__":
    asyncio.run(main())
