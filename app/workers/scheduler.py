from dataclasses import dataclass
from datetime import datetime, timedelta, timezone


@dataclass(slots=True)
class ScheduledJob:
    job_type: str
    entity_id: str
    run_at: datetime


def build_next_run(entity_id: str, job_type: str, interval_seconds: int) -> ScheduledJob:
    return ScheduledJob(
        job_type=job_type,
        entity_id=entity_id,
        run_at=datetime.now(timezone.utc) + timedelta(seconds=interval_seconds),
    )
