from __future__ import annotations

from dataclasses import asdict, dataclass

from eth_abi import decode as abi_decode
from eth_abi import encode as abi_encode
from eth_utils import to_checksum_address

from app.core.config import get_settings
from app.integrations.monad.rpc_client import MonadRpcClient


SELECTORS = {
    "getValidator": "0x2b6d639a",
    "getDelegator": "0x573c1ce0",
    "getWithdrawalRequest": "0x56fa2045",
    "getConsensusValidatorSet": "0xfb29b729",
    "getSnapshotValidatorSet": "0xde66a368",
    "getExecutionValidatorSet": "0x7cb074df",
    "getDelegations": "0x4fd66050",
    "getDelegators": "0xa0843a26",
    "getEpoch": "0x757991a8",
    "getProposerValId": "0xfbacb0be",
}


@dataclass(slots=True)
class EpochInfo:
    epoch: int
    in_epoch_delay_period: bool


@dataclass(slots=True)
class ValidatorState:
    validator_id: int
    auth_address: str
    flags: int
    stake: int
    acc_reward_per_token: int
    commission: int
    unclaimed_rewards: int
    consensus_stake: int
    consensus_commission: int
    snapshot_stake: int
    snapshot_commission: int
    secp_pubkey: str
    bls_pubkey: str


@dataclass(slots=True)
class DelegatorState:
    validator_id: int
    delegator: str
    stake: int
    acc_reward_per_token: int
    unclaimed_rewards: int
    delta_stake: int
    next_delta_stake: int
    delta_epoch: int
    next_delta_epoch: int


@dataclass(slots=True)
class WithdrawalRequestState:
    validator_id: int
    delegator: str
    withdraw_id: int
    withdrawal_amount: int
    acc_reward_per_token: int
    withdraw_epoch: int


@dataclass(slots=True)
class ValidatorSetPage:
    is_done: bool
    next_index: int
    validator_ids: list[int]


@dataclass(slots=True)
class DelegationsPage:
    is_done: bool
    next_val_id: int
    validator_ids: list[int]


@dataclass(slots=True)
class DelegatorsPage:
    is_done: bool
    next_delegator: str
    delegators: list[str]


class StakingReader:
    def __init__(self, rpc_url: str | None = None, staking_address: str | None = None) -> None:
        settings = get_settings()
        self.rpc_client = MonadRpcClient(rpc_url)
        self.staking_address = to_checksum_address(
            staking_address or settings.staking_precompile_address
        )

    async def get_epoch(self) -> EpochInfo:
        raw = await self._eth_call("getEpoch", [], [], ["uint64", "bool"])
        return EpochInfo(epoch=int(raw[0]), in_epoch_delay_period=bool(raw[1]))

    async def get_proposer_val_id(self) -> int:
        raw = await self._eth_call("getProposerValId", [], [], ["uint64"])
        return int(raw[0])

    async def get_validator(self, validator_id: int) -> ValidatorState:
        raw = await self._eth_call(
            "getValidator",
            ["uint64"],
            [validator_id],
            [
                "address",
                "uint64",
                "uint256",
                "uint256",
                "uint256",
                "uint256",
                "uint256",
                "uint256",
                "uint256",
                "uint256",
                "bytes",
                "bytes",
            ],
        )
        return ValidatorState(
            validator_id=validator_id,
            auth_address=to_checksum_address(raw[0]),
            flags=int(raw[1]),
            stake=int(raw[2]),
            acc_reward_per_token=int(raw[3]),
            commission=int(raw[4]),
            unclaimed_rewards=int(raw[5]),
            consensus_stake=int(raw[6]),
            consensus_commission=int(raw[7]),
            snapshot_stake=int(raw[8]),
            snapshot_commission=int(raw[9]),
            secp_pubkey=raw[10].hex(),
            bls_pubkey=raw[11].hex(),
        )

    async def get_delegator(self, validator_id: int, delegator: str) -> DelegatorState:
        raw = await self._eth_call(
            "getDelegator",
            ["uint64", "address"],
            [validator_id, to_checksum_address(delegator)],
            ["uint256", "uint256", "uint256", "uint256", "uint256", "uint64", "uint64"],
        )
        return DelegatorState(
            validator_id=validator_id,
            delegator=to_checksum_address(delegator),
            stake=int(raw[0]),
            acc_reward_per_token=int(raw[1]),
            unclaimed_rewards=int(raw[2]),
            delta_stake=int(raw[3]),
            next_delta_stake=int(raw[4]),
            delta_epoch=int(raw[5]),
            next_delta_epoch=int(raw[6]),
        )

    async def get_withdrawal_request(
        self,
        validator_id: int,
        delegator: str,
        withdraw_id: int,
    ) -> WithdrawalRequestState:
        raw = await self._eth_call(
            "getWithdrawalRequest",
            ["uint64", "address", "uint8"],
            [validator_id, to_checksum_address(delegator), withdraw_id],
            ["uint256", "uint256", "uint64"],
        )
        return WithdrawalRequestState(
            validator_id=validator_id,
            delegator=to_checksum_address(delegator),
            withdraw_id=withdraw_id,
            withdrawal_amount=int(raw[0]),
            acc_reward_per_token=int(raw[1]),
            withdraw_epoch=int(raw[2]),
        )

    async def get_consensus_validator_set(self, start_index: int = 0) -> ValidatorSetPage:
        return await self._get_validator_set_page("getConsensusValidatorSet", start_index)

    async def get_snapshot_validator_set(self, start_index: int = 0) -> ValidatorSetPage:
        return await self._get_validator_set_page("getSnapshotValidatorSet", start_index)

    async def get_execution_validator_set(self, start_index: int = 0) -> ValidatorSetPage:
        return await self._get_validator_set_page("getExecutionValidatorSet", start_index)

    async def get_all_validator_sets(self) -> dict[str, list[int]]:
        return {
            "consensus": await self._read_full_validator_set("getConsensusValidatorSet"),
            "snapshot": await self._read_full_validator_set("getSnapshotValidatorSet"),
            "execution": await self._read_full_validator_set("getExecutionValidatorSet"),
        }

    async def get_delegations(self, delegator: str, start_val_id: int = 0) -> DelegationsPage:
        raw = await self._eth_call(
            "getDelegations",
            ["address", "uint64"],
            [to_checksum_address(delegator), start_val_id],
            ["bool", "uint64", "uint64[]"],
        )
        return DelegationsPage(
            is_done=bool(raw[0]),
            next_val_id=int(raw[1]),
            validator_ids=[int(item) for item in raw[2]],
        )

    async def get_all_delegations(self, delegator: str) -> list[int]:
        all_validator_ids: list[int] = []
        next_val_id = 0
        while True:
            page = await self.get_delegations(delegator, next_val_id)
            all_validator_ids.extend(page.validator_ids)
            if page.is_done:
                break
            next_val_id = page.next_val_id
        return all_validator_ids

    async def get_delegators(self, validator_id: int, start_delegator: str) -> DelegatorsPage:
        raw = await self._eth_call(
            "getDelegators",
            ["uint64", "address"],
            [validator_id, to_checksum_address(start_delegator)],
            ["bool", "address", "address[]"],
        )
        return DelegatorsPage(
            is_done=bool(raw[0]),
            next_delegator=to_checksum_address(raw[1]),
            delegators=[to_checksum_address(item) for item in raw[2]],
        )

    async def get_all_delegator_states(self, delegator: str) -> list[DelegatorState]:
        validator_ids = await self.get_all_delegations(delegator)
        states: list[DelegatorState] = []
        for validator_id in validator_ids:
            states.append(await self.get_delegator(validator_id, delegator))
        return states

    async def get_non_empty_withdrawals(
        self,
        validator_id: int,
        delegator: str,
    ) -> list[WithdrawalRequestState]:
        withdrawals: list[WithdrawalRequestState] = []
        for withdraw_id in range(256):
            state = await self.get_withdrawal_request(validator_id, delegator, withdraw_id)
            if state.withdrawal_amount > 0:
                withdrawals.append(state)
        return withdrawals

    async def get_all_non_empty_withdrawals(self, delegator: str) -> list[WithdrawalRequestState]:
        withdrawals: list[WithdrawalRequestState] = []
        validator_ids = await self.get_all_delegations(delegator)
        for validator_id in validator_ids:
            withdrawals.extend(await self.get_non_empty_withdrawals(validator_id, delegator))
        return withdrawals

    async def _get_validator_set_page(self, method: str, start_index: int) -> ValidatorSetPage:
        raw = await self._eth_call(
            method,
            ["uint32"],
            [start_index],
            ["bool", "uint32", "uint64[]"],
        )
        return ValidatorSetPage(
            is_done=bool(raw[0]),
            next_index=int(raw[1]),
            validator_ids=[int(item) for item in raw[2]],
        )

    async def _read_full_validator_set(self, method: str) -> list[int]:
        all_ids: list[int] = []
        next_index = 0
        while True:
            page = await self._get_validator_set_page(method, next_index)
            all_ids.extend(page.validator_ids)
            if page.is_done:
                break
            next_index = page.next_index
        return all_ids

    async def _eth_call(
        self,
        method: str,
        input_types: list[str],
        values: list[object],
        output_types: list[str],
    ) -> tuple:
        encoded_args = abi_encode(input_types, values).hex() if input_types else ""
        data = f"{SELECTORS[method]}{encoded_args}"
        response = await self.rpc_client.eth_call(self.staking_address, data)
        raw_result = response.result
        if not isinstance(raw_result, str):
            raise ValueError(f"Unexpected eth_call result for {method}: {raw_result!r}")
        hex_payload = raw_result[2:] if raw_result.startswith("0x") else raw_result
        decoded = abi_decode(output_types, bytes.fromhex(hex_payload))
        return decoded


def to_dict(instance: object) -> dict:
    return asdict(instance)
