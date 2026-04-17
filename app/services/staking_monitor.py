from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import DomainEvent, EntitySnapshot, WatchedEntity
from app.domain.enums import EntityStatus, EntityType
from app.integrations.monad.staking_reader import (
    StakingReader,
    to_dict,
)


class StakingMonitorService:
    async def check_entity(self, session: AsyncSession, entity: WatchedEntity) -> dict[str, Any]:
        if entity.entity_type == EntityType.VALIDATOR.value:
            return await self._check_validator(session, entity)
        if entity.entity_type == EntityType.DELEGATOR.value:
            return await self._check_delegator(session, entity)
        raise ValueError("Staking monitor can only check validator or delegator entities")

    async def _check_validator(
        self,
        session: AsyncSession,
        entity: WatchedEntity,
    ) -> dict[str, Any]:
        if entity.validator_id is None:
            raise ValueError("Validator entity has no validator_id")

        validator_id = int(entity.validator_id)
        previous_snapshot = await self._get_previous_snapshot(session, entity)
        previous_payload = previous_snapshot.payload_json if previous_snapshot else {}
        previous_sets = previous_payload.get("sets", {})
        previous_total_stake = int(previous_payload.get("stake", 0))

        now = datetime.now(timezone.utc)
        reader = StakingReader()
        validator = await reader.get_validator(validator_id)
        validator_sets = await reader.get_all_validator_sets()
        payload = {
            "network": entity.network,
            "validator_id": validator_id,
            **to_dict(validator),
            "sets": {
                "execution": validator_id in validator_sets["execution"],
                "consensus": validator_id in validator_sets["consensus"],
                "snapshot": validator_id in validator_sets["snapshot"],
            },
        }

        entity.status = EntityStatus.OK.value
        entity.last_checked_at = now
        entity.last_ok_at = now

        snapshot = EntitySnapshot(
            entity_id=entity.id,
            snapshot_type="validator",
            collected_at=now,
            payload_json=payload,
            payload_hash=self._payload_hash(payload),
            source_name="monad_staking",
            is_success=True,
        )
        session.add(snapshot)

        event_types: list[str] = []
        if previous_snapshot is not None:
            for set_name in ("execution", "consensus", "snapshot"):
                previous_state = bool(previous_sets.get(set_name))
                current_state = bool(payload["sets"][set_name])
                if previous_state != current_state:
                    event_types.append(
                        f"validator_{'entered' if current_state else 'left'}_{set_name}_set"
                    )

            current_total_stake = int(payload["stake"])
            if current_total_stake > previous_total_stake:
                event_types.append("validator_total_stake_increase")
            if current_total_stake < previous_total_stake:
                event_types.append("validator_total_stake_drop")

            if int(payload["unclaimed_rewards"]) != int(previous_payload.get("unclaimed_rewards", 0)):
                event_types.append("validator_unclaimed_rewards_changed")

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
                    body=self._body(event_type, payload, previous_payload),
                    previous_payload_json=previous_payload or None,
                    current_payload_json=payload,
                    occurred_at=now,
                )
            )

        await session.commit()
        await session.refresh(entity)
        return {"entity_id": str(entity.id), "status": entity.status, "payload": payload, "events": event_types}

    async def _check_delegator(
        self,
        session: AsyncSession,
        entity: WatchedEntity,
    ) -> dict[str, Any]:
        if not entity.address:
            raise ValueError("Delegator entity has no address")

        previous_snapshot = await self._get_previous_snapshot(session, entity)
        previous_payload = previous_snapshot.payload_json if previous_snapshot else {}
        previous_map = {
            int(item["validator_id"]): item for item in previous_payload.get("delegations", [])
        }
        previous_rewards = int(previous_payload.get("total_rewards_claimable", 0))

        now = datetime.now(timezone.utc)
        reader = StakingReader()
        epoch_info = await reader.get_epoch()
        delegator_states = await reader.get_all_delegator_states(entity.address)
        withdrawals = await reader.get_all_non_empty_withdrawals(entity.address)

        delegations_payload: list[dict[str, Any]] = []
        total_staked = 0
        total_rewards_claimable = 0
        for state in delegator_states:
            item = to_dict(state)
            delegations_payload.append(item)
            total_staked += int(state.stake) + int(state.delta_stake) + int(state.next_delta_stake)
            total_rewards_claimable += int(state.unclaimed_rewards)

        withdrawals_payload = [to_dict(item) for item in withdrawals]
        payload = {
            "network": entity.network,
            "address": entity.address,
            "epoch": asdict(epoch_info),
            "total_staked": total_staked,
            "total_rewards_claimable": total_rewards_claimable,
            "delegations": sorted(delegations_payload, key=lambda item: int(item["validator_id"])),
            "withdrawals": sorted(
                withdrawals_payload,
                key=lambda item: (int(item["validator_id"]), int(item["withdraw_id"])),
            ),
        }

        entity.status = EntityStatus.OK.value
        entity.last_checked_at = now
        entity.last_ok_at = now

        snapshot = EntitySnapshot(
            entity_id=entity.id,
            snapshot_type="delegator",
            collected_at=now,
            payload_json=payload,
            payload_hash=self._payload_hash(payload),
            source_name="monad_staking",
            is_success=True,
        )
        session.add(snapshot)

        event_types: list[str] = []
        if previous_snapshot is not None:
            current_map = {int(item["validator_id"]): item for item in payload["delegations"]}
            for validator_id, item in current_map.items():
                previous = previous_map.get(validator_id)
                current_stake = int(item["stake"]) + int(item["delta_stake"]) + int(item["next_delta_stake"])
                if previous is None:
                    event_types.append(f"delegation_created:{validator_id}")
                    continue

                previous_stake = (
                    int(previous["stake"])
                    + int(previous["delta_stake"])
                    + int(previous["next_delta_stake"])
                )
                if current_stake > previous_stake:
                    event_types.append(f"delegation_increased:{validator_id}")
                if current_stake < previous_stake:
                    event_types.append(f"delegation_decreased:{validator_id}")

            removed_validator_ids = sorted(set(previous_map) - set(current_map))
            for validator_id in removed_validator_ids:
                event_types.append(f"delegation_removed:{validator_id}")

            if total_rewards_claimable != previous_rewards:
                event_types.append("delegator_rewards_changed")

            previous_withdrawals = {
                (int(item["validator_id"]), int(item["withdraw_id"])): item
                for item in previous_payload.get("withdrawals", [])
            }
            current_withdrawals = {
                (int(item["validator_id"]), int(item["withdraw_id"])): item
                for item in payload["withdrawals"]
            }
            for key, item in current_withdrawals.items():
                prev = previous_withdrawals.get(key)
                if prev is None:
                    event_types.append(f"withdrawal_detected:{key[0]}:{key[1]}")
                    continue
                if int(item["withdrawal_amount"]) != int(prev["withdrawal_amount"]):
                    event_types.append(f"withdrawal_changed:{key[0]}:{key[1]}")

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
                    body=self._body(event_type, payload, previous_payload),
                    previous_payload_json=previous_payload or None,
                    current_payload_json=payload,
                    occurred_at=now,
                )
            )

        await session.commit()
        await session.refresh(entity)
        return {"entity_id": str(entity.id), "status": entity.status, "payload": payload, "events": event_types}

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

    def _payload_hash(self, payload: dict[str, Any]) -> str:
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def _severity(self, event_type: str) -> str:
        if "left_consensus_set" in event_type or "left_execution_set" in event_type:
            return "critical"
        if "stake_drop" in event_type or "delegation_decreased" in event_type:
            return "warning"
        return "info"

    def _title(self, event_type: str, entity: WatchedEntity) -> str:
        label = entity.label or entity.address or entity.rpc_url or str(entity.id)
        return f"{event_type.replace('_', ' ').title()}: {label}"

    def _body(
        self,
        event_type: str,
        payload: dict[str, Any],
        previous_payload: dict[str, Any],
    ) -> str:
        if event_type.startswith("validator_"):
            return (
                f"Validator {payload.get('validator_id')} changed state. "
                f"Stake={payload.get('stake')} sets={payload.get('sets')}"
            )
        if event_type.startswith("delegation_"):
            return (
                f"Delegator {payload.get('address')} changed delegation state. "
                f"Total staked={payload.get('total_staked')}"
            )
        if event_type.startswith("withdrawal_"):
            return (
                f"Delegator {payload.get('address')} has withdrawal changes. "
                f"Current withdrawals={len(payload.get('withdrawals', []))}"
            )
        if event_type == "delegator_rewards_changed":
            return (
                f"Claimable rewards changed from {previous_payload.get('total_rewards_claimable', 0)} "
                f"to {payload.get('total_rewards_claimable', 0)}."
            )
        return event_type
