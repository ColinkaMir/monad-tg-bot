from pydantic import BaseModel


class EventSummary(BaseModel):
    event_type: str
    title: str
    occurred_at: str


class WatchStatus(BaseModel):
    entity_id: str
    entity_type: str
    label: str | None
    display: str
    network: str
    status: str
    last_checked_at: str | None
    last_ok_at: str | None
    latest_snapshot_at: str | None
    latest_event: EventSummary | None
    details: dict

