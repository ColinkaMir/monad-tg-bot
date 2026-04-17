"""Initial schema."""

from pathlib import Path

from alembic import op


# revision identifiers, used by Alembic.
revision = "20260416_0001"
down_revision = None
branch_labels = None
depends_on = None


def _load_sql() -> str:
    root = Path(__file__).resolve().parents[2]
    return (root / "sql" / "001_initial_schema.sql").read_text(encoding="utf-8")


def upgrade() -> None:
    op.execute(_load_sql())


def downgrade() -> None:
    op.drop_index("ix_job_leases_job_type", table_name="job_leases")
    op.drop_table("job_leases")

    op.drop_index("ix_source_health_network", table_name="source_health")
    op.drop_index("ix_source_health_source_name", table_name="source_health")
    op.drop_table("source_health")

    op.drop_index("ix_alert_deliveries_chat_id", table_name="alert_deliveries")
    op.drop_table("alert_deliveries")

    op.drop_index("ix_domain_events_event_type", table_name="domain_events")
    op.drop_table("domain_events")

    op.drop_index("ix_entity_snapshots_entity_payload_hash", table_name="entity_snapshots")
    op.drop_index("ix_entity_snapshots_entity_collected_at", table_name="entity_snapshots")
    op.drop_table("entity_snapshots")

    op.drop_index("ix_alert_rules_alert_type", table_name="alert_rules")
    op.drop_table("alert_rules")

    op.drop_index("uq_watched_entities_user_rpc_url", table_name="watched_entities")
    op.drop_index("uq_watched_entities_user_address", table_name="watched_entities")
    op.drop_index("uq_watched_entities_user_validator", table_name="watched_entities")
    op.drop_index("ix_watched_entities_type_status_last_checked", table_name="watched_entities")
    op.drop_table("watched_entities")

    op.drop_table("watch_groups")

    op.drop_table("telegram_chats")

    op.drop_table("users")
