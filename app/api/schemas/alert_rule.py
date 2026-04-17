from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class AlertRuleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    entity_id: UUID
    alert_type: str
    severity: str
    is_enabled: bool
    cooldown_seconds: int
    threshold_value_numeric: Decimal | None
    threshold_percent_numeric: Decimal | None
    threshold_text: str | None
    config_json: dict
    created_at: datetime
    updated_at: datetime


class AlertRuleUpdate(BaseModel):
    severity: str | None = None
    is_enabled: bool | None = None
    cooldown_seconds: int | None = None
    threshold_value_numeric: Decimal | None = None
    threshold_percent_numeric: Decimal | None = None
    threshold_text: str | None = None
    config_json: dict | None = None
