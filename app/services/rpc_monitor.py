from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import DomainEvent, EntitySnapshot, WatchedEntity
from app.domain.enums import EntityStatus, EntityType
from app.integrations.monad.rpc_client import MonadRpcClient


@dataclass(slots=True)
class RpcCheckResult:
    entity_id: str
    status: str
    payload: dict[str, Any]
    events: list[str]


class RpcMonitorService:
    def __init__(self, expected_version: str | None = None) -> None:
        self.expected_version = expected_version

    async def check_entity(self, session: AsyncSession, entity: WatchedEntity) -> RpcCheckResult:
        if entity.entity_type != EntityType.RPC.value:
            raise ValueError("RPC monitor can only check rpc entities")
        if not entity.rpc_url:
            raise ValueError("RPC entity has no rpc_url")

        previous_snapshot = await self._get_previous_snapshot(session, entity)
        previous_payload = previous_snapshot.payload_json if previous_snapshot else {}
        previous_online = previous_payload.get("is_online")
        now = datetime.now(timezone.utc)
        event_types: list[str] = []

        client = MonadRpcClient(entity.rpc_url)
        try:
            block_result = await client.call("eth_blockNumber")
            sync_result = await client.call("eth_syncing")
            version_result = await client.call("web3_clientVersion")
            chain_result = await client.call("eth_chainId")

            reference_block = await self._get_reference_block()
            block_number = int(block_result.result, 16) if isinstance(block_result.result, str) else 0
            lag_blocks = max(reference_block - block_number, 0) if reference_block is not None else None
            is_syncing = bool(sync_result.result) and sync_result.result is not False
            payload = {
                "network": entity.network,
                "rpc_url": entity.rpc_url,
                "is_online": True,
                "chain_id": chain_result.result,
                "client_version": version_result.result,
                "block_number": block_number,
                "reference_block_number": reference_block,
                "lag_blocks": lag_blocks,
                "is_syncing": is_syncing,
                "latency_ms": max(
                    block_result.latency_ms,
                    sync_result.latency_ms,
                    version_result.latency_ms,
                    chain_result.latency_ms,
                ),
            }
            entity.status = EntityStatus.OK.value
            entity.last_ok_at = now

            if previous_online is False:
                event_types.append("rpc_recovered")
            if lag_blocks is not None and lag_blocks > 3 and previous_payload.get("lag_blocks", 0) <= 3:
                event_types.append("rpc_lag_started")
            if lag_blocks is not None and previous_payload.get("lag_blocks", 0) > 3 and lag_blocks <= 3:
                event_types.append("rpc_lag_resolved")
            if (
                self.expected_version
                and version_result.result != self.expected_version
                and previous_payload.get("client_version") != version_result.result
            ):
                event_types.append("rpc_version_mismatch")

            snapshot = EntitySnapshot(
                entity_id=entity.id,
                snapshot_type="rpc",
                collected_at=now,
                block_number=block_number,
                payload_json=payload,
                payload_hash=self._payload_hash(payload),
                source_name="monad_rpc",
                source_latency_ms=payload["latency_ms"],
                is_success=True,
            )
        except Exception as exc:  # pragma: no cover - network failure path
            payload = {
                "network": entity.network,
                "rpc_url": entity.rpc_url,
                "is_online": False,
                "error": str(exc),
            }
            entity.status = EntityStatus.ERROR.value
            if previous_online is not False:
                event_types.append("rpc_offline")
            snapshot = EntitySnapshot(
                entity_id=entity.id,
                snapshot_type="rpc",
                collected_at=now,
                payload_json=payload,
                payload_hash=self._payload_hash(payload),
                source_name="monad_rpc",
                is_success=False,
                error_code=exc.__class__.__name__,
                error_message=str(exc),
            )

        entity.last_checked_at = now
        session.add(snapshot)

        for event_type in event_types:
            session.add(
                DomainEvent(
                    entity_id=entity.id,
                    watch_group_id=entity.watch_group_id,
                    event_type=event_type,
                    event_key=f"{event_type}:{entity.id}:{snapshot.payload_hash}",
                    severity=self._severity(event_type),
                    state="new",
                    title=self._title(event_type, entity),
                    body=self._body(event_type, payload),
                    previous_payload_json=previous_payload or None,
                    current_payload_json=payload,
                    occurred_at=now,
                )
            )

        await session.commit()
        await session.refresh(entity)
        return RpcCheckResult(
            entity_id=str(entity.id),
            status=entity.status,
            payload=payload,
            events=event_types,
        )

    async def _get_previous_snapshot(
        self,
        session: AsyncSession,
        entity: WatchedEntity,
    ) -> EntitySnapshot | None:
        result = await session.execute(
            select(EntitySnapshot)
            .where(EntitySnapshot.entity_id == entity.id)
            .order_by(EntitySnapshot.collected_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def _get_reference_block(self) -> int | None:
        reference_client = MonadRpcClient()
        if not reference_client.rpc_url:
            return None
        result = await reference_client.call("eth_blockNumber")
        return int(result.result, 16) if isinstance(result.result, str) else None

    def _payload_hash(self, payload: dict[str, Any]) -> str:
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def _severity(self, event_type: str) -> str:
        if event_type in {"rpc_offline", "rpc_version_mismatch"}:
            return "critical"
        if event_type in {"rpc_lag_started"}:
            return "warning"
        return "info"

    def _title(self, event_type: str, entity: WatchedEntity) -> str:
        label = entity.label or entity.rpc_url or str(entity.id)
        return f"{event_type.replace('_', ' ').title()}: {label}"

    def _body(self, event_type: str, payload: dict[str, Any]) -> str:
        if event_type == "rpc_offline":
            return f"RPC endpoint is offline: {payload.get('error', 'unknown error')}"
        if event_type == "rpc_recovered":
            return "RPC endpoint has recovered and responds again."
        if event_type == "rpc_lag_started":
            return f"RPC is lagging behind the reference node by {payload.get('lag_blocks')} blocks."
        if event_type == "rpc_lag_resolved":
            return "RPC lag returned to normal range."
        if event_type == "rpc_version_mismatch":
            return (
                f"Current version {payload.get('client_version')} does not match "
                f"expected {self.expected_version}."
            )
        return event_type
