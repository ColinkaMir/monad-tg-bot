from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.resolver import ResolveInput, ResolveOutput
from app.api.schemas.status import WatchStatus
from app.api.schemas.watch import WatchCreate, WatchRead
from app.db.models import WatchedEntity
from app.domain.enums import EntityType
from app.db.session import get_session
from app.services.entity_resolver import EntityResolver
from app.services.rpc_monitor import RpcMonitorService
from app.services.staking_monitor import StakingMonitorService
from app.services.watches import build_watch_summary, get_last_event, get_latest_snapshot

router = APIRouter(prefix="/watches", tags=["watches"])


@router.get("", response_model=list[WatchRead])
async def list_watches(session: AsyncSession = Depends(get_session)) -> list[WatchRead]:
    result = await session.execute(select(WatchedEntity).order_by(WatchedEntity.created_at.desc()))
    return [WatchRead.model_validate(item) for item in result.scalars().all()]


@router.get("/{entity_id}", response_model=WatchRead)
async def get_watch(entity_id: UUID, session: AsyncSession = Depends(get_session)) -> WatchRead:
    entity = await session.get(WatchedEntity, entity_id)
    if entity is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Watch not found")
    return WatchRead.model_validate(entity)


@router.post("", response_model=WatchRead, status_code=status.HTTP_201_CREATED)
async def create_watch(
    payload: WatchCreate,
    session: AsyncSession = Depends(get_session),
) -> WatchRead:
    entity = WatchedEntity(**payload.model_dump(mode="json"))
    session.add(entity)
    await session.commit()
    await session.refresh(entity)
    return WatchRead.model_validate(entity)


@router.post("/resolve", response_model=ResolveOutput)
async def resolve_watch_input(payload: ResolveInput) -> ResolveOutput:
    resolver = EntityResolver()
    candidate = resolver.resolve(payload.raw_input, payload.network)
    return ResolveOutput(
        entity_type=candidate.entity_type.value,
        network=candidate.network.value,
        label=candidate.label,
        validator_id=candidate.validator_id,
        address=candidate.address,
        rpc_url=candidate.rpc_url,
        source_meta_json=candidate.source_meta_json,
    )


@router.get("/{entity_id}/status", response_model=WatchStatus)
async def get_watch_status(
    entity_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> WatchStatus:
    entity = await session.get(WatchedEntity, entity_id)
    if entity is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Watch not found")

    snapshot = await get_latest_snapshot(session, entity.id)
    event = await get_last_event(session, entity.id)
    summary = build_watch_summary(entity, snapshot, event)
    return WatchStatus.model_validate(summary)


@router.post("/{entity_id}/check-rpc")
async def check_rpc_watch(
    entity_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> dict:
    entity = await session.get(WatchedEntity, entity_id)
    if entity is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Watch not found")
    if entity.entity_type != EntityType.RPC.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only rpc watches can be checked by this endpoint",
        )

    service = RpcMonitorService()
    result = await service.check_entity(session, entity)
    return {
        "entity_id": result.entity_id,
        "status": result.status,
        "events": result.events,
        "payload": result.payload,
    }


@router.post("/{entity_id}/refresh")
async def refresh_watch(
    entity_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> dict:
    entity = await session.get(WatchedEntity, entity_id)
    if entity is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Watch not found")

    if entity.entity_type == EntityType.RPC.value:
        result = await RpcMonitorService().check_entity(session, entity)
        return {
            "entity_id": result.entity_id,
            "status": result.status,
            "events": result.events,
            "payload": result.payload,
        }

    if entity.entity_type in {EntityType.VALIDATOR.value, EntityType.DELEGATOR.value}:
        return await StakingMonitorService().check_entity(session, entity)

    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported entity type")
