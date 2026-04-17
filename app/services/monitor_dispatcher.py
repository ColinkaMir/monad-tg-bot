from __future__ import annotations

from datetime import datetime, timedelta, timezone
import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import WatchedEntity
from app.domain.enums import EntityType
from app.services.rpc_monitor import RpcMonitorService
from app.services.staking_monitor import StakingMonitorService

logger = logging.getLogger(__name__)


class MonitorDispatcher:
    def __init__(self) -> None:
        self.rpc_monitor = RpcMonitorService()
        self.staking_monitor = StakingMonitorService()

    async def run_due_checks(self, session: AsyncSession, limit: int = 50) -> list[dict]:
        entities = await self._get_due_entities(session, limit=limit)
        results: list[dict] = []
        for entity in entities:
            try:
                if entity.entity_type == EntityType.RPC.value:
                    result = await self.rpc_monitor.check_entity(session, entity)
                    results.append(
                        {
                            "entity_id": result.entity_id,
                            "entity_type": entity.entity_type,
                            "status": result.status,
                            "events": result.events,
                        }
                    )
                    continue

                if entity.entity_type in {EntityType.VALIDATOR.value, EntityType.DELEGATOR.value}:
                    result = await self.staking_monitor.check_entity(session, entity)
                    results.append(
                        {
                            "entity_id": result["entity_id"],
                            "entity_type": entity.entity_type,
                            "status": result["status"],
                            "events": result["events"],
                        }
                    )
            except Exception:  # pragma: no cover - best-effort worker isolation
                logger.exception("Failed to process entity %s of type %s", entity.id, entity.entity_type)
        return results

    async def _get_due_entities(self, session: AsyncSession, limit: int) -> list[WatchedEntity]:
        result = await session.execute(
            select(WatchedEntity)
            .where(WatchedEntity.is_active.is_(True))
            .order_by(WatchedEntity.last_checked_at.asc().nullsfirst(), WatchedEntity.created_at.asc())
        )
        now = datetime.now(timezone.utc)
        due_entities: list[WatchedEntity] = []
        for entity in result.scalars().all():
            if entity.last_checked_at is None:
                due_entities.append(entity)
            else:
                next_due = entity.last_checked_at + timedelta(seconds=entity.check_interval_seconds)
                if next_due <= now:
                    due_entities.append(entity)
            if len(due_entities) >= limit:
                break
        return due_entities
