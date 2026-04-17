from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from uuid import UUID

from app.db.models import AlertRule

SEVERITIES = {"info", "warning", "critical"}


@dataclass(slots=True)
class ParsedAlertRuleEdit:
    rule_id: UUID
    patch: dict
    summary: list[str]


def parse_alert_rule_edit(raw_args: str, *, current_rule: AlertRule) -> ParsedAlertRuleEdit:
    tokens = [token.strip() for token in raw_args.split() if token.strip()]
    if not tokens:
        raise ValueError("Используй: /alertset <rule_id> on|off severity=warning cooldown=600 value=5 percent=10")

    try:
        rule_id = UUID(tokens[0])
    except ValueError as exc:
        raise ValueError("Первый аргумент должен быть rule_id в формате UUID.") from exc

    if len(tokens) == 1:
        raise ValueError("Нужен хотя бы один параметр изменения: on/off, severity=..., cooldown=..., value=..., percent=..., quiet=..., tz=..., minsev=...")

    patch: dict = {}
    config_json = dict(current_rule.config_json or {})
    summary: list[str] = []

    for token in tokens[1:]:
        lowered = token.lower()
        if lowered in {"on", "enable", "enabled"}:
            patch["is_enabled"] = True
            summary.append("enabled")
            continue
        if lowered in {"off", "disable", "disabled"}:
            patch["is_enabled"] = False
            summary.append("disabled")
            continue

        if "=" not in token:
            raise ValueError(f"Не понимаю параметр: {token}")

        key, value = token.split("=", 1)
        key = key.lower().strip()
        value = value.strip()

        if key == "severity":
            severity = value.lower()
            if severity not in SEVERITIES:
                raise ValueError("severity должен быть info, warning или critical.")
            patch["severity"] = severity
            summary.append(f"severity={severity}")
            continue

        if key == "cooldown":
            cooldown = int(value)
            if cooldown < 0:
                raise ValueError("cooldown должен быть >= 0.")
            patch["cooldown_seconds"] = cooldown
            summary.append(f"cooldown={cooldown}s")
            continue

        if key in {"value", "minvalue"}:
            patch["threshold_value_numeric"] = _parse_decimal_or_none(value)
            summary.append(f"value={value}")
            continue

        if key in {"percent", "minpercent"}:
            patch["threshold_percent_numeric"] = _parse_decimal_or_none(value)
            summary.append(f"percent={value}")
            continue

        if key == "text":
            patch["threshold_text"] = None if value.lower() in {"off", "none", "null"} else value
            summary.append(f"text={value}")
            continue

        if key == "minsev":
            if value.lower() in {"off", "none", "null"}:
                config_json.pop("minimum_event_severity", None)
                summary.append("minsev=off")
            else:
                severity = value.lower()
                if severity not in SEVERITIES:
                    raise ValueError("minsev должен быть info, warning или critical.")
                config_json["minimum_event_severity"] = severity
                summary.append(f"minsev={severity}")
            continue

        if key == "quiet":
            if value.lower() in {"off", "none", "null"}:
                config_json.pop("quiet_hours", None)
                summary.append("quiet=off")
            else:
                start_hour, end_hour = _parse_quiet_hours(value)
                quiet = dict(config_json.get("quiet_hours") or {})
                quiet["start_hour"] = start_hour
                quiet["end_hour"] = end_hour
                config_json["quiet_hours"] = quiet
                summary.append(f"quiet={start_hour}-{end_hour}")
            continue

        if key == "tz":
            quiet = dict(config_json.get("quiet_hours") or {})
            if value.lower() in {"off", "none", "null"}:
                quiet.pop("timezone", None)
                if quiet:
                    config_json["quiet_hours"] = quiet
                else:
                    config_json.pop("quiet_hours", None)
                summary.append("tz=off")
            else:
                quiet["timezone"] = value
                config_json["quiet_hours"] = quiet
                summary.append(f"tz={value}")
            continue

        if key in {"critical", "critical_overrides"}:
            bool_value = _parse_bool(value)
            config_json["critical_overrides"] = bool_value
            summary.append(f"critical_overrides={str(bool_value).lower()}")
            continue

        raise ValueError(f"Неизвестный параметр: {key}")

    patch["config_json"] = config_json
    return ParsedAlertRuleEdit(rule_id=rule_id, patch=patch, summary=summary)


def _parse_decimal_or_none(value: str) -> Decimal | None:
    if value.lower() in {"off", "none", "null"}:
        return None
    try:
        decimal_value = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError(f"Не удалось распарсить число: {value}") from exc
    if decimal_value < 0:
        raise ValueError("Числовой threshold должен быть >= 0.")
    return decimal_value


def _parse_quiet_hours(value: str) -> tuple[int, int]:
    if "-" not in value:
        raise ValueError("quiet должен быть в формате quiet=23-8")
    start_raw, end_raw = value.split("-", 1)
    start_hour = int(start_raw)
    end_hour = int(end_raw)
    if not 0 <= start_hour <= 23 or not 0 <= end_hour <= 23:
        raise ValueError("Часы quiet должны быть в диапазоне 0..23.")
    return start_hour, end_hour


def _parse_bool(value: str) -> bool:
    lowered = value.lower()
    if lowered in {"1", "true", "yes", "on"}:
        return True
    if lowered in {"0", "false", "no", "off"}:
        return False
    raise ValueError("Булево значение должно быть true/false, yes/no, on/off или 1/0.")
