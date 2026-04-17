CREATE EXTENSION IF NOT EXISTS "pgcrypto";

CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    telegram_user_id BIGINT NOT NULL UNIQUE,
    username VARCHAR(255),
    language_code VARCHAR(16),
    timezone VARCHAR(64) NOT NULL DEFAULT 'UTC',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE telegram_chats (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    telegram_chat_id BIGINT NOT NULL UNIQUE,
    chat_type VARCHAR(32) NOT NULL DEFAULT 'private',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE watch_groups (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    network VARCHAR(32) NOT NULL,
    label VARCHAR(255) NOT NULL,
    description TEXT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE watched_entities (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    watch_group_id UUID REFERENCES watch_groups(id) ON DELETE SET NULL,
    user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    entity_type VARCHAR(32) NOT NULL,
    network VARCHAR(32) NOT NULL,
    label VARCHAR(255),
    validator_id NUMERIC(20, 0),
    address VARCHAR(128),
    rpc_url TEXT,
    source_meta_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    status VARCHAR(32) NOT NULL DEFAULT 'pending',
    last_checked_at TIMESTAMPTZ,
    last_ok_at TIMESTAMPTZ,
    check_interval_seconds INTEGER NOT NULL DEFAULT 60,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX ix_watched_entities_type_status_last_checked
    ON watched_entities (entity_type, status, last_checked_at);

CREATE UNIQUE INDEX uq_watched_entities_user_validator
    ON watched_entities (user_id, network, validator_id)
    WHERE validator_id IS NOT NULL;

CREATE UNIQUE INDEX uq_watched_entities_user_address
    ON watched_entities (user_id, network, address)
    WHERE address IS NOT NULL;

CREATE UNIQUE INDEX uq_watched_entities_user_rpc_url
    ON watched_entities (user_id, network, rpc_url)
    WHERE rpc_url IS NOT NULL;

CREATE TABLE alert_rules (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    entity_id UUID NOT NULL REFERENCES watched_entities(id) ON DELETE CASCADE,
    alert_type VARCHAR(64) NOT NULL,
    severity VARCHAR(16) NOT NULL DEFAULT 'info',
    is_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    cooldown_seconds INTEGER NOT NULL DEFAULT 0,
    threshold_value_numeric NUMERIC(38, 18),
    threshold_percent_numeric NUMERIC(18, 6),
    threshold_text TEXT,
    config_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX ix_alert_rules_alert_type ON alert_rules (alert_type);

CREATE TABLE entity_snapshots (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    entity_id UUID NOT NULL REFERENCES watched_entities(id) ON DELETE CASCADE,
    snapshot_type VARCHAR(32) NOT NULL,
    collected_at TIMESTAMPTZ NOT NULL,
    block_number NUMERIC(38, 0),
    epoch_number NUMERIC(38, 0),
    payload_json JSONB NOT NULL,
    payload_hash VARCHAR(128) NOT NULL,
    source_name VARCHAR(64) NOT NULL,
    source_latency_ms INTEGER,
    is_success BOOLEAN NOT NULL DEFAULT TRUE,
    error_code VARCHAR(64),
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX ix_entity_snapshots_entity_collected_at
    ON entity_snapshots (entity_id, collected_at DESC);

CREATE INDEX ix_entity_snapshots_entity_payload_hash
    ON entity_snapshots (entity_id, payload_hash);

CREATE TABLE domain_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    entity_id UUID NOT NULL REFERENCES watched_entities(id) ON DELETE CASCADE,
    watch_group_id UUID REFERENCES watch_groups(id) ON DELETE SET NULL,
    event_type VARCHAR(64) NOT NULL,
    event_key VARCHAR(255) NOT NULL UNIQUE,
    severity VARCHAR(16) NOT NULL DEFAULT 'info',
    state VARCHAR(32) NOT NULL DEFAULT 'new',
    title VARCHAR(255) NOT NULL,
    body TEXT NOT NULL,
    previous_payload_json JSONB,
    current_payload_json JSONB NOT NULL,
    occurred_at TIMESTAMPTZ NOT NULL,
    resolved_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX ix_domain_events_event_type ON domain_events (event_type);

CREATE TABLE alert_deliveries (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_id UUID NOT NULL REFERENCES domain_events(id) ON DELETE CASCADE,
    alert_rule_id UUID NOT NULL REFERENCES alert_rules(id) ON DELETE CASCADE,
    telegram_chat_id BIGINT NOT NULL,
    delivery_key VARCHAR(255) NOT NULL UNIQUE,
    status VARCHAR(32) NOT NULL DEFAULT 'new',
    attempts INTEGER NOT NULL DEFAULT 0,
    telegram_message_id BIGINT,
    sent_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX ix_alert_deliveries_chat_id ON alert_deliveries (telegram_chat_id);

CREATE TABLE source_health (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_name VARCHAR(64) NOT NULL,
    network VARCHAR(32) NOT NULL,
    status VARCHAR(32) NOT NULL,
    last_ok_at TIMESTAMPTZ,
    last_error_at TIMESTAMPTZ,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX ix_source_health_source_name ON source_health (source_name);
CREATE INDEX ix_source_health_network ON source_health (network);

CREATE TABLE job_leases (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    job_type VARCHAR(64) NOT NULL,
    entity_id VARCHAR(64),
    lease_key VARCHAR(255) NOT NULL UNIQUE,
    leased_until TIMESTAMPTZ NOT NULL,
    worker_id VARCHAR(128) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX ix_job_leases_job_type ON job_leases (job_type);

