from datetime import datetime

from sqlalchemy import DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.models.base_mixins import TimestampMixin, UUIDPrimaryKeyMixin


class SourceHealth(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "source_health"

    source_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    network: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    last_ok_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_message: Mapped[str | None] = mapped_column(Text)


class JobLease(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "job_leases"

    job_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    entity_id: Mapped[str | None] = mapped_column(String(64))
    lease_key: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    leased_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    worker_id: Mapped[str] = mapped_column(String(128), nullable=False)
