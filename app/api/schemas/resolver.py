from pydantic import BaseModel, Field

from app.domain.enums import Network


class ResolveInput(BaseModel):
    raw_input: str = Field(min_length=1)
    network: Network = Network.MAINNET


class ResolveOutput(BaseModel):
    entity_type: str
    network: str
    label: str
    validator_id: int | None = None
    address: str | None = None
    rpc_url: str | None = None
    source_meta_json: dict

