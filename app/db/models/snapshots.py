import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.models.base_mixins import TimestampMixin, UUIDPrimaryKeyMixin


class EntitySnapshot(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "entity_snapshots"

    entity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("watched_entities.id", ondelete="CASCADE"),
        nullable=False,
    )
    snapshot_type: Mapped[str] = mapped_column(String(32), nullable=False)
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    block_number: Mapped[Decimal | None] = mapped_column(Numeric(38, 0))
    epoch_number: Mapped[Decimal | None] = mapped_column(Numeric(38, 0))
    payload_json: Mapped[dict] = mapped_column(JSONB, nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    source_name: Mapped[str] = mapped_column(String(64), nullable=False)
    source_latency_ms: Mapped[int | None] = mapped_column(Integer)
    is_success: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_message: Mapped[str | None] = mapped_column(Text)

    entity = relationship("WatchedEntity", back_populates="snapshots")

