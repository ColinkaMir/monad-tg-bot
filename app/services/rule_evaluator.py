from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from app.db.models import AlertRule, DomainEvent

WEI_PER_MON = Decimal("1000000000000000000")
SEVERITY_RANK = {"info": 1, "warning": 2, "critical": 3}
RECOVERY_EVENTS = {"rpc_recovered", "rpc_lag_resolved"}


@dataclass(slots=True)
class RuleEvaluation:
    passes: bool
    reason: str | None = None
    metric_value: Decimal | None = None
    threshold_value: Decimal | None = None
    threshold_percent: Decimal | None = None


def evaluate_rule(
    rule: AlertRule,
    event: DomainEvent,
    *,
    event_base_type: str,
    user_timezone: str | None = None,
) -> RuleEvaluation:
    severity_check = _check_minimum_severity(rule, event)
    if not severity_check.passes:
        return severity_check

    quiet_hours_check = _check_quiet_hours(rule, event, user_timezone=user_timezone)
    if not quiet_hours_check.passes:
        return quiet_hours_check

    if event_base_type in RECOVERY_EVENTS:
        return RuleEvaluation(passes=True)

    threshold_check = _check_thresholds(rule, event, event_base_type=event_base_type)
    return threshold_check


def _check_minimum_severity(rule: AlertRule, event: DomainEvent) -> RuleEvaluation:
    minimum = (rule.config_json or {}).get("minimum_event_severity")
    if not minimum:
        return RuleEvaluation(passes=True)

    event_rank = SEVERITY_RANK.get(event.severity, 1)
    minimum_rank = SEVERITY_RANK.get(str(minimum), 1)
    if event_rank < minimum_rank:
        return RuleEvaluation(passes=False, reason="severity_below_minimum")
    return RuleEvaluation(passes=True)


def _check_quiet_hours(
    rule: AlertRule,
    event: DomainEvent,
    *,
    user_timezone: str | None,
) -> RuleEvaluation:
    config = rule.config_json or {}
    quiet_hours = config.get("quiet_hours")
    if not quiet_hours:
        return RuleEvaluation(passes=True)

    if event.severity == "critical" and config.get("critical_overrides", True):
        return RuleEvaluation(passes=True)

    tz_name = quiet_hours.get("timezone") or user_timezone or "UTC"
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = timezone.utc

    start_hour = int(quiet_hours.get("start_hour", 23))
    end_hour = int(quiet_hours.get("end_hour", 8))
    local_dt = event.occurred_at.astimezone(tz)
    current_hour = local_dt.hour

    if _hour_in_range(current_hour, start_hour, end_hour):
        return RuleEvaluation(passes=False, reason="quiet_hours")
    return RuleEvaluation(passes=True)


def _hour_in_range(hour: int, start_hour: int, end_hour: int) -> bool:
    if start_hour == end_hour:
        return True
    if start_hour < end_hour:
        return start_hour <= hour < end_hour
    return hour >= start_hour or hour < end_hour


def _check_thresholds(rule: AlertRule, event: DomainEvent, *, event_base_type: str) -> RuleEvaluation:
    metric = _event_metric(event, event_base_type=event_base_type)
    if metric is None:
        return RuleEvaluation(passes=True)

    metric_value, percent_value = metric
    threshold_value = _to_decimal(rule.threshold_value_numeric)
    threshold_percent = _to_decimal(rule.threshold_percent_numeric)

    if threshold_value is not None and metric_value is not None and metric_value < threshold_value:
        return RuleEvaluation(
            passes=False,
            reason="below_value_threshold",
            metric_value=metric_value,
            threshold_value=threshold_value,
            threshold_percent=threshold_percent,
        )

    if threshold_percent is not None and percent_value is not None and percent_value < threshold_percent:
        return RuleEvaluation(
            passes=False,
            reason="below_percent_threshold",
            metric_value=metric_value,
            threshold_value=threshold_value,
            threshold_percent=threshold_percent,
        )

    return RuleEvaluation(
        passes=True,
        metric_value=metric_value,
        threshold_value=threshold_value,
        threshold_percent=threshold_percent,
    )


def _event_metric(
    event: DomainEvent,
    *,
    event_base_type: str,
) -> tuple[Decimal | None, Decimal | None] | None:
    current_payload = event.current_payload_json or {}
    previous_payload = event.previous_payload_json or {}

    if event_base_type == "rpc_lag_started":
        lag_blocks = current_payload.get("lag_blocks")
        return (_to_decimal(lag_blocks), None)

    if event_base_type in {"validator_total_stake_drop", "validator_total_stake_increase"}:
        previous = int(previous_payload.get("stake", 0))
        current = int(current_payload.get("stake", 0))
        return _delta_mon_and_percent(previous, current)

    if event_base_type == "validator_unclaimed_rewards_changed":
        previous = int(previous_payload.get("unclaimed_rewards", 0))
        current = int(current_payload.get("unclaimed_rewards", 0))
        delta_mon = _wei_to_mon(abs(current - previous))
        return (delta_mon, None)

    if event_base_type == "delegator_rewards_changed":
        previous = int(previous_payload.get("total_rewards_claimable", 0))
        current = int(current_payload.get("total_rewards_claimable", 0))
        delta_mon = _wei_to_mon(abs(current - previous))
        return (delta_mon, None)

    if event_base_type in {
        "delegation_created",
        "delegation_increased",
        "delegation_decreased",
        "delegation_removed",
    }:
        validator_id = _event_validator_id(event.event_type)
        previous_total = _delegation_total(previous_payload, validator_id)
        current_total = _delegation_total(current_payload, validator_id)
        return _delta_mon_and_percent(previous_total, current_total)

    if event_base_type in {"withdrawal_detected", "withdrawal_changed"}:
        key = _event_withdrawal_key(event.event_type)
        if key is None:
            return None
        previous_amount = _withdrawal_amount(previous_payload, key[0], key[1])
        current_amount = _withdrawal_amount(current_payload, key[0], key[1])
        delta_mon = _wei_to_mon(abs(current_amount - previous_amount))
        return (delta_mon if delta_mon > 0 else _wei_to_mon(current_amount), None)

    return None


def _event_validator_id(event_type: str) -> int | None:
    parts = event_type.split(":")
    if len(parts) >= 2 and parts[1].isdigit():
        return int(parts[1])
    return None


def _event_withdrawal_key(event_type: str) -> tuple[int, int] | None:
    parts = event_type.split(":")
    if len(parts) >= 3 and parts[1].isdigit() and parts[2].isdigit():
        return int(parts[1]), int(parts[2])
    return None


def _delegation_total(payload: dict, validator_id: int | None) -> int:
    if validator_id is None:
        return 0
    for item in payload.get("delegations", []):
        if int(item["validator_id"]) == validator_id:
            return int(item["stake"]) + int(item["delta_stake"]) + int(item["next_delta_stake"])
    return 0


def _withdrawal_amount(payload: dict, validator_id: int, withdraw_id: int) -> int:
    for item in payload.get("withdrawals", []):
        if int(item["validator_id"]) == validator_id and int(item["withdraw_id"]) == withdraw_id:
            return int(item["withdrawal_amount"])
    return 0


def _delta_mon_and_percent(previous_value: int, current_value: int) -> tuple[Decimal, Decimal | None]:
    delta = abs(current_value - previous_value)
    delta_mon = _wei_to_mon(delta)
    if previous_value <= 0:
        return delta_mon, None
    percent = (Decimal(delta) * Decimal(100)) / Decimal(previous_value)
    return delta_mon, percent


def _wei_to_mon(value: int) -> Decimal:
    return Decimal(value) / WEI_PER_MON


def _to_decimal(value: object) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))
