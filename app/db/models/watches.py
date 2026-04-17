import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.models.base_mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.domain.enums import EntityStatus, EntityType, Network


class WatchGroup(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "watch_groups"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    network: Mapped[str] = mapped_column(String(32), nullable=False, default=Network.MAINNET.value)
    label: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")

    user = relationship("User", back_populates="watch_groups")
    watched_entities = relationship("WatchedEntity", back_populates="watch_group")
    domain_events = relationship("DomainEvent", back_populates="watch_group")


class WatchedEntity(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "watched_entities"
    __table_args__ = (
        Index(
            "ix_watched_entities_type_status_last_checked",
            "entity_type",
            "status",
            "last_checked_at",
        ),
        Index(
            "uq_watched_entities_user_validator",
            "user_id",
            "network",
            "validator_id",
            unique=True,
            postgresql_where=text("validator_id IS NOT NULL"),
        ),
        Index(
            "uq_watched_entities_user_address",
            "user_id",
            "network",
            "address",
            unique=True,
            postgresql_where=text("address IS NOT NULL"),
        ),
        Index(
            "uq_watched_entities_user_rpc_url",
            "user_id",
            "network",
            "rpc_url",
            unique=True,
            postgresql_where=text("rpc_url IS NOT NULL"),
        ),
    )

    watch_group_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("watch_groups.id", ondelete="SET NULL")
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    entity_type: Mapped[str] = mapped_column(String(32), nullable=False, default=EntityType.VALIDATOR.value)
    network: Mapped[str] = mapped_column(String(32), nullable=False, default=Network.MAINNET.value)
    label: Mapped[str | None] = mapped_column(String(255))
    validator_id: Mapped[Decimal | None] = mapped_column(Numeric(20, 0))
    address: Mapped[str | None] = mapped_column(String(128))
    rpc_url: Mapped[str | None] = mapped_column(Text)
    source_meta_json: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default=EntityStatus.PENDING.value)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_ok_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    check_interval_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")

    user = relationship("User", back_populates="watched_entities")
    watch_group = relationship("WatchGroup", back_populates="watched_entities")
    alert_rules = relationship("AlertRule", back_populates="entity")
    snapshots = relationship("EntitySnapshot", back_populates="entity")
    domain_events = relationship("DomainEvent", back_populates="entity")
