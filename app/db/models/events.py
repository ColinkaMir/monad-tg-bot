import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.models.base_mixins import TimestampMixin, UUIDPrimaryKeyMixin


class DomainEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "domain_events"

    entity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("watched_entities.id", ondelete="CASCADE"),
        nullable=False,
    )
    watch_group_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("watch_groups.id", ondelete="SET NULL")
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    event_key: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="info")
    state: Mapped[str] = mapped_column(String(32), nullable=False, default="new")
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    previous_payload_json: Mapped[dict | None] = mapped_column(JSONB)
    current_payload_json: Mapped[dict] = mapped_column(JSONB, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    entity = relationship("WatchedEntity", back_populates="domain_events")
    watch_group = relationship("WatchGroup", back_populates="domain_events")
    deliveries = relationship("AlertDelivery", back_populates="event")

