from __future__ import annotations

import html

from aiogram import Bot
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AlertDelivery, DomainEvent, TelegramChat, WatchedEntity
from app.services.alert_rules import AlertRuleService


class TelegramNotificationService:
    def __init__(self, bot: Bot) -> None:
        self.bot = bot
        self.rule_service = AlertRuleService()

    async def deliver_pending_events(self, session: AsyncSession, limit: int = 20) -> list[dict]:
        result = await session.execute(
            select(DomainEvent)
            .where(DomainEvent.state == "new")
            .order_by(DomainEvent.created_at.asc())
            .limit(limit)
        )
        events = list(result.scalars().all())
        deliveries: list[dict] = []

        for event in events:
            entity = await session.get(WatchedEntity, event.entity_id)
            if entity is None or entity.user_id is None:
                event.state = "delivery_failed"
                await session.commit()
                deliveries.append(
                    {"event_id": str(event.id), "status": event.state, "reason": "missing_entity_or_user"}
                )
                continue

            matched_rules = await self.rule_service.match_rules_for_event(session, event)
            if not matched_rules:
                event.state = "suppressed"
                await session.commit()
                deliveries.append(
                    {"event_id": str(event.id), "status": event.state, "reason": "no_matching_rules"}
                )
                continue

            chats_result = await session.execute(
                select(TelegramChat)
                .where(TelegramChat.user_id == entity.user_id, TelegramChat.is_active.is_(True))
                .order_by(TelegramChat.created_at.asc())
            )
            chats = list(chats_result.scalars().all())
            if not chats:
                event.state = "delivery_failed"
                await session.commit()
                deliveries.append(
                    {"event_id": str(event.id), "status": event.state, "reason": "no_active_chats"}
                )
                continue

            event_deliveries: list[AlertDelivery] = []
            sent_any = False
            failed = False
            suppressed_any = False

            for matched in matched_rules:
                if not matched.evaluation.passes:
                    suppressed_any = True
                    for chat in chats:
                        event_deliveries.append(
                            AlertDelivery(
                                event_id=event.id,
                                alert_rule_id=matched.rule.id,
                                telegram_chat_id=chat.telegram_chat_id,
                                delivery_key=(
                                    f"{event.id}:{matched.rule.id}:{chat.telegram_chat_id}:"
                                    f"suppressed:{matched.evaluation.reason or 'rule'}"
                                ),
                                status="suppressed",
                            )
                        )
                    continue

                if matched.is_in_cooldown:
                    suppressed_any = True
                    for chat in chats:
                        event_deliveries.append(
                            AlertDelivery(
                                event_id=event.id,
                                alert_rule_id=matched.rule.id,
                                telegram_chat_id=chat.telegram_chat_id,
                                delivery_key=f"{event.id}:{matched.rule.id}:{chat.telegram_chat_id}:suppressed",
                                status="suppressed",
                            )
                        )
                    continue

                try:
                    for chat in chats:
                        message = await self.bot.send_message(
                            chat.telegram_chat_id,
                            self._render_message(event, entity, matched.rule.alert_type),
                        )
                        event_deliveries.append(
                            AlertDelivery(
                                event_id=event.id,
                                alert_rule_id=matched.rule.id,
                                telegram_chat_id=chat.telegram_chat_id,
                                delivery_key=f"{event.id}:{matched.rule.id}:{chat.telegram_chat_id}",
                                status="sent",
                                attempts=1,
                                telegram_message_id=message.message_id,
                                sent_at=message.date,
                            )
                        )
                    sent_any = True
                except Exception as exc:  # pragma: no cover - Telegram/network failure path
                    failed = True
                    for chat in chats:
                        event_deliveries.append(
                            AlertDelivery(
                                event_id=event.id,
                                alert_rule_id=matched.rule.id,
                                telegram_chat_id=chat.telegram_chat_id,
                                delivery_key=f"{event.id}:{matched.rule.id}:{chat.telegram_chat_id}:failed",
                                status="delivery_failed",
                                attempts=1,
                            )
                        )
                    deliveries.append(
                        {
                            "event_id": str(event.id),
                            "status": "delivery_failed",
                            "reason": exc.__class__.__name__,
                            "rule": matched.rule.alert_type,
                        }
                    )

            for delivery in event_deliveries:
                session.add(delivery)

            if sent_any:
                event.state = "sent"
            elif failed:
                event.state = "delivery_failed"
            elif suppressed_any:
                event.state = "suppressed"
            else:
                event.state = "suppressed"
            await session.commit()
            deliveries.append({"event_id": str(event.id), "status": event.state})

        return deliveries

    def _render_message(self, event: DomainEvent, entity: WatchedEntity, rule_type: str) -> str:
        target = entity.label or entity.rpc_url or entity.address or (
            f"validator #{int(entity.validator_id)}" if entity.validator_id is not None else str(entity.id)
        )
        lines = [
            f"<b>{html.escape(event.title)}</b>",
            f"Target: <code>{html.escape(target)}</code>",
            f"Type: <code>{html.escape(entity.entity_type)}</code>",
            f"Network: <code>{html.escape(entity.network)}</code>",
            f"Rule: <code>{html.escape(rule_type)}</code>",
            "",
            html.escape(event.body),
        ]
        return "\n".join(lines)
