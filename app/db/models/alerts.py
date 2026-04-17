import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.models.base_mixins import TimestampMixin, UUIDPrimaryKeyMixin


class AlertRule(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "alert_rules"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("watched_entities.id", ondelete="CASCADE"),
        nullable=False,
    )
    alert_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="info")
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    cooldown_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    threshold_value_numeric: Mapped[Decimal | None] = mapped_column(Numeric(38, 18))
    threshold_percent_numeric: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    threshold_text: Mapped[str | None] = mapped_column(Text)
    config_json: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )

    user = relationship("User", back_populates="alert_rules")
    entity = relationship("WatchedEntity", back_populates="alert_rules")
    deliveries = relationship("AlertDelivery", back_populates="alert_rule")


class AlertDelivery(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "alert_deliveries"

    event_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("domain_events.id", ondelete="CASCADE"), nullable=False)
    alert_rule_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("alert_rules.id", ondelete="CASCADE"),
        nullable=False,
    )
    telegram_chat_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    delivery_key: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="new")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    telegram_message_id: Mapped[int | None] = mapped_column(BigInteger)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    alert_rule = relationship("AlertRule", back_populates="deliveries")
    event = relationship("DomainEvent", back_populates="deliveries")
