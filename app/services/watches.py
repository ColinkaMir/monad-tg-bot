from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import DomainEvent, EntitySnapshot, User, WatchedEntity
from app.domain.enums import EntityType, Network
from app.services.alert_rules import AlertRuleService
from app.services.entity_resolver import ResolvedEntityCandidate


async def create_watch_from_candidate(
    session: AsyncSession,
    user: User | None,
    candidate: ResolvedEntityCandidate,
) -> WatchedEntity:
    stmt = _candidate_lookup_stmt(candidate)
    if user is not None:
        stmt = stmt.where(WatchedEntity.user_id == user.id)
    else:
        stmt = stmt.where(WatchedEntity.user_id.is_(None))

    result = await session.execute(stmt)
    existing = result.scalar_one_or_none()
    if existing is not None:
        return existing

    entity = WatchedEntity(
        user_id=user.id if user else None,
        entity_type=candidate.entity_type.value,
        network=candidate.network.value,
        label=candidate.label,
        validator_id=Decimal(candidate.validator_id) if candidate.validator_id is not None else None,
        address=candidate.address,
        rpc_url=candidate.rpc_url,
        source_meta_json=candidate.source_meta_json,
        check_interval_seconds=60 if candidate.entity_type is EntityType.RPC else 300,
        is_active=True,
    )
    session.add(entity)
    await session.commit()
    await session.refresh(entity)
    if user is not None:
        await AlertRuleService().ensure_default_rules(session, user.id, entity.id, entity.entity_type)
    return entity


async def list_user_watches(session: AsyncSession, user_id: UUID) -> list[WatchedEntity]:
    result = await session.execute(
        select(WatchedEntity)
        .where(WatchedEntity.user_id == user_id)
        .order_by(WatchedEntity.created_at.desc())
    )
    return list(result.scalars().all())


async def get_user_watch(
    session: AsyncSession,
    user_id: UUID,
    entity_id: UUID,
) -> WatchedEntity | None:
    result = await session.execute(
        select(WatchedEntity).where(WatchedEntity.id == entity_id, WatchedEntity.user_id == user_id)
    )
    return result.scalar_one_or_none()


async def get_latest_snapshot(
    session: AsyncSession,
    entity_id: UUID,
) -> EntitySnapshot | None:
    result = await session.execute(
        select(EntitySnapshot)
        .where(EntitySnapshot.entity_id == entity_id)
        .order_by(EntitySnapshot.collected_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def get_last_event(
    session: AsyncSession,
    entity_id: UUID,
) -> DomainEvent | None:
    result = await session.execute(
        select(DomainEvent)
        .where(DomainEvent.entity_id == entity_id)
        .order_by(DomainEvent.occurred_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


def build_watch_summary(
    entity: WatchedEntity,
    snapshot: EntitySnapshot | None,
    event: DomainEvent | None,
) -> dict:
    payload = snapshot.payload_json if snapshot else {}
    summary = {
        "entity_id": str(entity.id),
        "entity_type": entity.entity_type,
        "label": entity.label,
        "network": entity.network,
        "status": entity.status,
        "last_checked_at": entity.last_checked_at.isoformat() if entity.last_checked_at else None,
        "last_ok_at": entity.last_ok_at.isoformat() if entity.last_ok_at else None,
        "latest_snapshot_at": snapshot.collected_at.isoformat() if snapshot else None,
        "latest_event": {
            "event_type": event.event_type,
            "title": event.title,
            "occurred_at": event.occurred_at.isoformat(),
        }
        if event
        else None,
        "details": payload,
    }

    if entity.entity_type == EntityType.VALIDATOR.value:
        summary["display"] = f"Validator #{int(entity.validator_id or 0)}"
    elif entity.entity_type == EntityType.DELEGATOR.value:
        summary["display"] = entity.address
    else:
        summary["display"] = entity.rpc_url

    return summary


def _candidate_lookup_stmt(candidate: ResolvedEntityCandidate) -> Select[tuple[WatchedEntity]]:
    stmt = select(WatchedEntity).where(WatchedEntity.network == candidate.network.value)
    if candidate.entity_type is EntityType.VALIDATOR:
        return stmt.where(WatchedEntity.validator_id == candidate.validator_id)
    if candidate.entity_type is EntityType.DELEGATOR:
        return stmt.where(WatchedEntity.address == candidate.address)
    return stmt.where(WatchedEntity.rpc_url == candidate.rpc_url)


def format_watch_line(entity: WatchedEntity, snapshot: EntitySnapshot | None = None) -> str:
    checked = entity.last_checked_at.strftime("%Y-%m-%d %H:%M UTC") if entity.last_checked_at else "never"
    suffix = ""
    if entity.entity_type == EntityType.VALIDATOR.value and entity.validator_id is not None:
        suffix = f"validator #{int(entity.validator_id)}"
    elif entity.entity_type == EntityType.DELEGATOR.value:
        suffix = entity.address or "delegator"
    elif entity.entity_type == EntityType.RPC.value:
        suffix = entity.rpc_url or "rpc"

    details = ""
    if snapshot and entity.entity_type == EntityType.RPC.value:
        lag = snapshot.payload_json.get("lag_blocks")
        version = snapshot.payload_json.get("client_version")
        details = f" | lag={lag} | version={version}"

    return f"{entity.id} | {entity.status} | {suffix} | checked={checked}{details}"


def pretty_status_text(summary: dict) -> str:
    lines = [
        f"Watch: {summary['display']}",
        f"Type: {summary['entity_type']}",
        f"Network: {summary['network']}",
        f"Status: {summary['status']}",
        f"Last checked: {summary['last_checked_at'] or 'never'}",
        f"Last ok: {summary['last_ok_at'] or 'never'}",
    ]

    latest_event = summary.get("latest_event")
    if latest_event:
        lines.append(
            f"Latest event: {latest_event['event_type']} at {latest_event['occurred_at']}"
        )

    details = summary.get("details") or {}
    if details:
        interesting_keys = ("block_number", "lag_blocks", "client_version", "is_online", "is_syncing")
        for key in interesting_keys:
            if key in details:
                lines.append(f"{key}: {details[key]}")
    return "\n".join(lines)
