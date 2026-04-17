from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Iterable
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AlertDelivery, AlertRule, DomainEvent, User
from app.domain.enums import EntityType
from app.services.rule_evaluator import RuleEvaluation, evaluate_rule

EVENT_RULE_ALIASES: dict[str, tuple[str, ...]] = {
    "rpc_recovered": ("rpc_offline",),
    "rpc_lag_resolved": ("rpc_lag_started",),
}

DEFAULT_RULE_SPECS: dict[str, list[dict]] = {
    EntityType.RPC.value: [
        {"alert_type": "rpc_offline", "severity": "critical", "cooldown_seconds": 300},
        {
            "alert_type": "rpc_lag_started",
            "severity": "warning",
            "cooldown_seconds": 300,
            "threshold_value_numeric": 3,
        },
        {"alert_type": "rpc_version_mismatch", "severity": "critical", "cooldown_seconds": 1800},
    ],
    EntityType.VALIDATOR.value: [
        {"alert_type": "validator_left_consensus_set", "severity": "critical", "cooldown_seconds": 900},
        {"alert_type": "validator_left_execution_set", "severity": "critical", "cooldown_seconds": 900},
        {
            "alert_type": "validator_total_stake_drop",
            "severity": "warning",
            "cooldown_seconds": 1800,
            "threshold_percent_numeric": 5,
        },
        {
            "alert_type": "validator_unclaimed_rewards_changed",
            "severity": "info",
            "cooldown_seconds": 3600,
            "threshold_value_numeric": 1,
        },
    ],
    EntityType.DELEGATOR.value: [
        {"alert_type": "delegation_created", "severity": "info", "cooldown_seconds": 300},
        {
            "alert_type": "delegation_increased",
            "severity": "info",
            "cooldown_seconds": 600,
            "threshold_value_numeric": 1,
        },
        {
            "alert_type": "delegation_decreased",
            "severity": "warning",
            "cooldown_seconds": 600,
            "threshold_value_numeric": 1,
        },
        {
            "alert_type": "withdrawal_detected",
            "severity": "warning",
            "cooldown_seconds": 600,
            "threshold_value_numeric": 1,
        },
        {
            "alert_type": "delegator_rewards_changed",
            "severity": "info",
            "cooldown_seconds": 3600,
            "threshold_value_numeric": 1,
        },
    ],
}


@dataclass(slots=True)
class MatchedRule:
    rule: AlertRule
    event_base_type: str
    is_in_cooldown: bool
    cooldown_until: datetime | None
    evaluation: RuleEvaluation


class AlertRuleService:
    async def ensure_default_rules(
        self,
        session: AsyncSession,
        user_id: UUID,
        entity_id: UUID,
        entity_type: str,
    ) -> list[AlertRule]:
        result = await session.execute(
            select(AlertRule).where(AlertRule.user_id == user_id, AlertRule.entity_id == entity_id)
        )
        existing = list(result.scalars().all())
        if existing:
            return existing

        specs = DEFAULT_RULE_SPECS.get(entity_type, [])
        rules: list[AlertRule] = []
        for spec in specs:
            rule = AlertRule(
                user_id=user_id,
                entity_id=entity_id,
                alert_type=spec["alert_type"],
                severity=spec["severity"],
                cooldown_seconds=spec["cooldown_seconds"],
                is_enabled=True,
                threshold_value_numeric=spec.get("threshold_value_numeric"),
                threshold_percent_numeric=spec.get("threshold_percent_numeric"),
                config_json=spec.get("config_json", {}),
            )
            session.add(rule)
            rules.append(rule)

        await session.commit()
        for rule in rules:
            await session.refresh(rule)
        return rules

    async def get_entity_rules(self, session: AsyncSession, entity_id: UUID) -> list[AlertRule]:
        result = await session.execute(
            select(AlertRule)
            .where(AlertRule.entity_id == entity_id)
            .order_by(AlertRule.created_at.asc(), AlertRule.alert_type.asc())
        )
        return list(result.scalars().all())

    async def get_rule_for_user(
        self,
        session: AsyncSession,
        *,
        user_id: UUID,
        rule_id: UUID,
    ) -> AlertRule | None:
        result = await session.execute(
            select(AlertRule).where(AlertRule.id == rule_id, AlertRule.user_id == user_id)
        )
        return result.scalar_one_or_none()

    async def update_rule(
        self,
        session: AsyncSession,
        *,
        rule: AlertRule,
        patch: dict,
    ) -> AlertRule:
        for field in (
            "severity",
            "is_enabled",
            "cooldown_seconds",
            "threshold_value_numeric",
            "threshold_percent_numeric",
            "threshold_text",
        ):
            if field in patch:
                setattr(rule, field, patch[field])

        if "config_json" in patch:
            merged_config = dict(rule.config_json or {})
            for key, value in patch["config_json"].items():
                if value is None:
                    merged_config.pop(key, None)
                else:
                    merged_config[key] = value
            rule.config_json = merged_config

        await session.commit()
        await session.refresh(rule)
        return rule

    async def match_rules_for_event(
        self,
        session: AsyncSession,
        event: DomainEvent,
    ) -> list[MatchedRule]:
        event_base_type = base_event_type(event.event_type)
        candidate_types = {event_base_type, *EVENT_RULE_ALIASES.get(event_base_type, ())}

        result = await session.execute(
            select(AlertRule)
            .where(
                AlertRule.entity_id == event.entity_id,
                AlertRule.is_enabled.is_(True),
                AlertRule.alert_type.in_(sorted(candidate_types)),
            )
            .order_by(AlertRule.created_at.asc())
        )
        rules = list(result.scalars().all())
        user_timezone = None
        if rules:
            user = await session.get(User, rules[0].user_id)
            if user is not None:
                user_timezone = user.timezone
        matched: list[MatchedRule] = []
        for rule in rules:
            cooldown_until = await self._cooldown_until(session, rule)
            in_cooldown = cooldown_until is not None and cooldown_until > datetime.now(timezone.utc)
            evaluation = evaluate_rule(
                rule,
                event,
                event_base_type=event_base_type,
                user_timezone=user_timezone,
            )
            matched.append(
                MatchedRule(
                    rule=rule,
                    event_base_type=event_base_type,
                    is_in_cooldown=in_cooldown,
                    cooldown_until=cooldown_until,
                    evaluation=evaluation,
                )
            )
        return matched

    async def _cooldown_until(
        self,
        session: AsyncSession,
        rule: AlertRule,
    ) -> datetime | None:
        if rule.cooldown_seconds <= 0:
            return None

        result = await session.execute(
            select(AlertDelivery)
            .where(
                AlertDelivery.alert_rule_id == rule.id,
                AlertDelivery.status == "sent",
            )
            .order_by(AlertDelivery.sent_at.desc(), AlertDelivery.created_at.desc())
            .limit(1)
        )
        delivery = result.scalar_one_or_none()
        if delivery is None or delivery.sent_at is None:
            return None
        return delivery.sent_at + timedelta(seconds=rule.cooldown_seconds)


def base_event_type(event_type: str) -> str:
    return event_type.split(":", 1)[0]


def unique_rule_types(rules: Iterable[AlertRule]) -> list[str]:
    return sorted({rule.alert_type for rule in rules})
