from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator

from app.domain.enums import EntityStatus, EntityType, Network


class WatchCreate(BaseModel):
    user_id: UUID | None = None
    watch_group_id: UUID | None = None
    entity_type: EntityType
    network: Network = Network.MAINNET
    label: str | None = Field(default=None, max_length=255)
    validator_id: int | None = Field(default=None, ge=0)
    address: str | None = Field(default=None, min_length=2, max_length=128)
    rpc_url: HttpUrl | None = None
    source_meta_json: dict = Field(default_factory=dict)
    status: EntityStatus = EntityStatus.PENDING
    check_interval_seconds: int = Field(default=60, ge=10)
    is_active: bool = True

    @model_validator(mode="after")
    def ensure_identifier_matches_type(self) -> "WatchCreate":
        if self.entity_type is EntityType.VALIDATOR and self.validator_id is None:
            raise ValueError("validator_id is required for validator watches")
        if self.entity_type is EntityType.DELEGATOR and not self.address:
            raise ValueError("address is required for delegator watches")
        if self.entity_type is EntityType.RPC and self.rpc_url is None:
            raise ValueError("rpc_url is required for rpc watches")
        return self


class WatchRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID | None
    watch_group_id: UUID | None
    entity_type: EntityType
    network: Network
    label: str | None
    validator_id: int | None
    address: str | None
    rpc_url: str | None
    source_meta_json: dict
    status: EntityStatus
    last_checked_at: datetime | None
    last_ok_at: datetime | None
    check_interval_seconds: int
    is_active: bool
    created_at: datetime
    updated_at: datetime

