from enum import StrEnum


class Network(StrEnum):
    MAINNET = "mainnet"
    TESTNET = "testnet"
    DEVNET = "devnet"


class EntityType(StrEnum):
    VALIDATOR = "validator"
    DELEGATOR = "delegator"
    RPC = "rpc"


class EntityStatus(StrEnum):
    PENDING = "pending"
    OK = "ok"
    DEGRADED = "degraded"
    ERROR = "error"
    DISABLED = "disabled"
