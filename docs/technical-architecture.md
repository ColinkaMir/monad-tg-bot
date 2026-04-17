# Technical Architecture: MonatTGbot

## 1. Purpose

This document translates the product specification into an engineering architecture for a Telegram-native monitoring platform focused on Monad validators, delegators, and RPC endpoints.

It covers:
- system boundaries;
- major runtime components;
- data model;
- normalized state collection;
- diff and event generation;
- alert delivery;
- deployment and scaling considerations.

## 2. Architecture principles

### 2.1. Official data first

Primary sources:
- Monad JSON-RPC
- Monad staking precompile via `eth_call`
- Monad upgrade instructions
- Monad changelog / official release metadata

Secondary sources:
- explorers
- public APIs
- community dashboards

Primary rule:
- use official RPC and staking state as the source of truth whenever practical.

### 2.2. Poll snapshots, then generate events

The MVP architecture is snapshot-driven:
1. collect normalized state
2. store current snapshot
3. compare with previous snapshot
4. generate domain events
5. apply user alert rules
6. deliver notifications

This avoids over-coupling alert logic directly into readers and workers.

### 2.3. Separate domains

The system has three main monitoring domains:
- `rpc_monitoring`
- `validator_monitoring`
- `staking_monitoring`

These domains can use different identifiers and polling cadences while still being grouped into one user-facing watch experience.

### 2.4. Idempotent event delivery

The system must:
- deduplicate equivalent events;
- allow retries without duplicate user notifications;
- separate raw state changes from alert delivery state.

## 3. High-level system

```mermaid
flowchart LR
    user["Telegram User"] --> tg["Telegram Bot"]
    tg --> api["Control API"]
    api --> db["PostgreSQL"]
    api --> redis["Redis"]

    redis --> scheduler["Scheduler"]
    redis --> workers["Monitoring Workers"]
    workers --> rpc["Monad RPC / Staking Precompile"]
    workers --> aux["Upgrade Metadata / Secondary Sources"]

    workers --> db
    workers --> notifier["Notification Engine"]
    notifier --> tg
```

## 4. Runtime components

### 4.1. Telegram bot layer

Responsibilities:
- commands and callback handling;
- basic FSM conversations;
- watch creation flow;
- alert rule controls;
- rendering watch status;
- receiving delivery requests from notifier.

Recommended stack:
- `aiogram` 3.x

### 4.2. Control API

Responsibilities:
- CRUD for watches and alert rules;
- input validation;
- entity resolution;
- watch status endpoints;
- internal endpoints used by worker-driven flows.

Recommended stack:
- `FastAPI`

### 4.3. Scheduler

Responsibilities:
- determine which entities are due for a check;
- enqueue jobs by entity type;
- reschedule failed or deferred work;
- enforce source-aware pacing.

MVP options:
- in-process `APScheduler`
- or Redis-backed periodic job dispatch

### 4.4. Monitoring workers

Responsibilities:
- execute due checks;
- talk to Monad RPC / staking precompile;
- build normalized snapshots;
- persist snapshots;
- trigger diff/event generation.

Logical queues:
- `rpc_health_queue`
- `validator_state_queue`
- `delegator_state_queue`
- `upgrade_watch_queue`
- `notify_queue`

### 4.5. Diff engine

Responsibilities:
- compare previous and current normalized state;
- derive meaningful domain events;
- keep event generation stable and deterministic.

The diff engine should be a shared application module rather than duplicated inside each reader.

### 4.6. Notification engine

Responsibilities:
- render outbound messages;
- apply cooldown and suppression rules;
- deduplicate deliveries;
- retry Telegram failures;
- send recovery notifications where appropriate.

## 5. Recommended stack

### 5.1. Application

- Python 3.11+
- FastAPI
- aiogram
- SQLAlchemy 2.x
- Alembic
- httpx
- pydantic

### 5.2. Storage and queue

- PostgreSQL
- Redis

### 5.3. Jobs

- MVP: APScheduler
- scale-oriented: Celery / RQ / dedicated queue workers

### 5.4. Observability

- structured logging
- Prometheus metrics
- optional Sentry integration

## 6. Domain model

### 6.1. Why not one universal identifier

Different monitoring objects naturally use different identifiers:
- validator: `validatorId`
- delegator: `address`
- RPC: `rpc_url`

The system should preserve those shapes and optionally group them under a single logical user-facing watch group.

### 6.2. Main entities

- `User`
- `TelegramChat`
- `WatchGroup`
- `WatchedEntity`
- `AlertRule`
- `EntitySnapshot`
- `DomainEvent`
- `AlertDelivery`
- `SourceHealth`
- `JobLease`

## 7. Suggested data model

### 7.1. users

- `id` UUID PK
- `telegram_user_id` bigint unique
- `username` text nullable
- `language_code` text nullable
- `timezone` text default `UTC`
- `is_active` boolean
- `created_at`
- `updated_at`

### 7.2. telegram_chats

- `id` UUID PK
- `user_id` UUID FK
- `telegram_chat_id` bigint unique
- `chat_type` text
- `is_active` boolean
- `created_at`

### 7.3. watch_groups

Logical grouping for related entities.

Example:
- label: `My Monad Validator`
- grouped entities:
  - validator id
  - delegator address
  - RPC URL

Fields:
- `id`
- `user_id`
- `network`
- `label`
- `description`
- `is_active`
- `created_at`
- `updated_at`

### 7.4. watched_entities

Fields:
- `id`
- `watch_group_id`
- `user_id`
- `entity_type`
- `network`
- `label`
- `validator_id`
- `address`
- `rpc_url`
- `source_meta_json`
- `status`
- `last_checked_at`
- `last_ok_at`
- `check_interval_seconds`
- `is_active`
- `created_at`
- `updated_at`

Recommended uniqueness:
- `(network, validator_id, user_id)` where validator id exists
- `(network, address, user_id)` where address exists
- `(network, rpc_url, user_id)` where rpc_url exists

### 7.5. alert_rules

Fields:
- `id`
- `user_id`
- `entity_id`
- `alert_type`
- `severity`
- `is_enabled`
- `cooldown_seconds`
- `threshold_value_numeric`
- `threshold_percent_numeric`
- `threshold_text`
- `config_json`
- `created_at`
- `updated_at`

Examples:
- `rpc_offline`
- `rpc_lag`
- `rpc_outdated_version`
- `validator_left_consensus_set`
- `validator_total_stake_drop`
- `delegation_changed`
- `withdrawal_matured`
- `rewards_threshold_reached`

### 7.6. entity_snapshots

Fields:
- `id`
- `entity_id`
- `snapshot_type`
- `collected_at`
- `block_number`
- `epoch_number`
- `payload_json`
- `payload_hash`
- `source_name`
- `source_latency_ms`
- `is_success`
- `error_code`
- `error_message`

### 7.7. domain_events

Raw domain events produced after diffing snapshots, before applying user-specific alert filtering.

Fields:
- `id`
- `entity_id`
- `watch_group_id`
- `event_type`
- `event_key`
- `severity`
- `state`
- `title`
- `body`
- `previous_payload_json`
- `current_payload_json`
- `occurred_at`
- `resolved_at`
- `created_at`

`event_key` is required for idempotency.

### 7.8. alert_deliveries

Fields:
- `id`
- `event_id`
- `alert_rule_id`
- `telegram_chat_id`
- `delivery_key`
- `status`
- `attempts`
- `telegram_message_id`
- `sent_at`
- `created_at`

### 7.9. source_health

Tracks source quality and availability:
- `source_name`
- `network`
- `status`
- `last_ok_at`
- `last_error_at`
- `error_message`
- `updated_at`

### 7.10. job_leases

Used for safe concurrency when multiple workers exist:
- `job_type`
- `entity_id`
- `lease_key`
- `leased_until`
- `worker_id`
- `created_at`
- `updated_at`

## 8. Normalized snapshot formats

All monitors should emit normalized payloads.

### 8.1. RPC snapshot

```json
{
  "network": "mainnet",
  "rpc_url": "https://rpc.example.com",
  "is_online": true,
  "chain_id": "10143",
  "client_version": "monad/v0.14.0",
  "block_number": 12345678,
  "is_syncing": false,
  "peer_count": null,
  "latency_ms": 382
}
```

### 8.2. Validator snapshot

```json
{
  "network": "mainnet",
  "validator_id": 128,
  "status": "active",
  "in_execution_set": true,
  "in_consensus_set": true,
  "in_snapshot_set": true,
  "total_stake": "1250000.00",
  "delegator_count": 482,
  "success_rate_24h": 0.992,
  "proposals_missed_24h": 2,
  "rewards_estimate_24h": "184.22"
}
```

### 8.3. Delegator snapshot

```json
{
  "network": "mainnet",
  "address": "0xabc...",
  "total_staked": "52000.00",
  "total_rewards_claimable": "124.55",
  "delegations": [
    {
      "validator_id": 128,
      "active_stake": "30000.00",
      "pending_stake": "0",
      "pending_unstake": "0",
      "rewards_claimable": "82.10"
    }
  ],
  "withdrawals": [
    {
      "validator_id": 128,
      "withdraw_id": 4,
      "amount": "5000.00",
      "status": "matured"
    }
  ]
}
```

## 9. Service modules

### 9.1. entity_resolver

Tasks:
- detect input type;
- normalize address / URL;
- extract validator id from text or explorer links;
- validate minimum input shape.

Contract:
- `resolve_input(raw_text, network) -> ResolvedEntityCandidate`

### 9.2. rpc_client

Wrapper over Monad JSON-RPC:
- `eth_blockNumber`
- `eth_syncing`
- `web3_clientVersion`
- `eth_chainId`
- additional methods if needed

Requirements:
- timeout
- retry with backoff
- structured errors
- latency measurement

### 9.3. staking_reader

Wrapper over Monad staking precompile.

Example methods:
- `get_validator(validator_id)`
- `get_delegator(validator_id, address)`
- `get_delegations(address, start_validator_id)`
- `get_delegators(validator_id, start_delegator)`
- `get_withdrawal_request(validator_id, address, withdraw_id)`

### 9.4. rpc_monitor

Produces RPC snapshots and events such as:
- `rpc_offline`
- `rpc_recovered`
- `rpc_lag_started`
- `rpc_lag_resolved`
- `rpc_version_mismatch`

### 9.5. validator_monitor

Produces validator snapshots and events such as:
- set membership changes
- total stake changes
- validator performance degradation

### 9.6. delegator_monitor

Produces delegator snapshots and events such as:
- delegation created
- delegation increased / decreased
- withdrawal detected / changed
- rewards changes

### 9.7. reference_network_state

Stores the shared reference state used for lag and version comparison:
- `network`
- `reference_block_number`
- `reference_epoch`
- `required_client_version`
- `release_url`
- `updated_at`

This should be centralized rather than recomputed independently inside each worker.

## 10. Main sequences

### 10.1. Add watch flow

```mermaid
sequenceDiagram
    participant U as User
    participant B as Telegram Bot
    participant API as Control API
    participant R as Entity Resolver
    participant DB as PostgreSQL

    U->>B: /add + input
    B->>API: create draft
    API->>R: resolve input
    R-->>API: resolved candidate
    API->>DB: save watched entity
    API-->>B: confirmation + default alerts
```

### 10.2. RPC check flow

```mermaid
sequenceDiagram
    participant S as Scheduler
    participant W as RPC Worker
    participant RPC as Monad RPC
    participant DB as PostgreSQL
    participant D as Diff Engine
    participant N as Notification Engine

    S->>W: check entity
    W->>RPC: fetch RPC state
    RPC-->>W: current state
    W->>DB: save snapshot
    W->>D: compare previous/current
    D-->>W: domain events
    W->>N: enqueue matched alerts
```

### 10.3. Delegator check flow

```mermaid
sequenceDiagram
    participant S as Scheduler
    participant W as Delegator Worker
    participant ST as Staking Reader
    participant DB as PostgreSQL
    participant D as Diff Engine
    participant N as Notification Engine

    S->>W: check delegator
    W->>ST: read delegations and withdrawals
    ST-->>W: staking state
    W->>DB: save snapshot
    W->>D: compare previous/current
    D-->>W: delegation events
    W->>N: enqueue notifications
```

## 11. Scheduling and queue strategy

### 11.1. Suggested polling intervals

- RPC: 30-60 seconds
- validator: 60-300 seconds
- delegator: 120-600 seconds
- upgrade metadata: 900-3600 seconds

### 11.2. Job model

Each due entity produces a lightweight job:
- `job_type`
- `entity_id`
- `scheduled_at`
- `priority`

At scale:
- scheduler marks due jobs
- workers claim jobs atomically
- leases prevent double-processing

### 11.3. Backpressure

If a source degrades:
- reduce polling frequency
- mark the source as degraded
- avoid mass false-positive outage alerts
- use fallback sources when appropriate

## 12. Event detection

### 12.1. RPC events

Compare:
- `is_online`
- `block_number`
- `is_syncing`
- `client_version`
- `chain_id`

Typical events:
- `rpc_offline`
- `rpc_recovered`
- `rpc_lag_started`
- `rpc_lag_resolved`
- `rpc_version_mismatch`
- `rpc_syncing_started`
- `rpc_syncing_resolved`
- `rpc_chain_mismatch`

### 12.2. Validator events

Compare:
- set membership
- status
- total stake
- delegator count
- success rate
- missed proposals

Typical events:
- `validator_entered_consensus_set`
- `validator_left_consensus_set`
- `validator_entered_execution_set`
- `validator_left_execution_set`
- `validator_total_stake_increase`
- `validator_total_stake_drop`
- `validator_delegator_count_changed`
- `validator_performance_degraded`

### 12.3. Delegator events

Compare:
- delegations
- withdrawals
- total claimable rewards

Typical events:
- `delegation_created`
- `delegation_increased`
- `delegation_decreased`
- `undelegate_requested`
- `withdrawal_pending`
- `withdrawal_matured`
- `withdrawal_executed`
- `rewards_threshold_reached`
- `rewards_stalled`
- `compound_detected`

## 13. Alert delivery rules

### 13.1. Cooldown

Each alert rule has a cooldown window.

Examples:
- `rpc_offline`: 10 minutes
- `lag`: 5 minutes
- `stake_drop`: 30 minutes

### 13.2. Recovery logic

Recovery notifications should only be sent after a stable recovery period, not after one transient success.

### 13.3. Quiet hours

During quiet hours:
- events can be buffered;
- or only critical notifications are sent.

### 13.4. Digest mode

Future optimization:
- group small stake changes into summaries;
- send periodic digests instead of many low-value alerts.

## 14. Error handling

### 14.1. Network errors

For RPC and external APIs:
- timeout
- retry 2-3 times
- exponential backoff
- source-level circuit breaking if needed

### 14.2. Invalid or partial state

If a snapshot is invalid:
- store failed snapshot metadata;
- do not generate business events from corrupt state;
- increment source error metrics;
- escalate internally if source failure becomes persistent.

### 14.3. Reference source degradation

If the reference RPC fails:
- do not instantly mark all monitored RPCs as unhealthy;
- degrade lag evaluation gracefully;
- use fallback reference providers where possible.

## 15. Security

### 15.1. Never store

- private keys
- seed phrases
- unnecessary user bearer tokens

### 15.2. Validate

- `rpc_url` must be valid `http` / `https`
- addresses should be normalized
- user text must be sanitized
- Telegram callback data must be validated against internal state

### 15.3. Secrets

Environment or secret manager:
- `TELEGRAM_BOT_TOKEN`
- `DATABASE_URL`
- `REDIS_URL`
- optional observability secrets

## 16. Observability

### 16.1. Logs

Useful structured fields:
- `trace_id`
- `worker_id`
- `entity_id`
- `entity_type`
- `network`
- `source_name`
- `latency_ms`
- `result`

### 16.2. Metrics

Suggested metrics:
- `jobs_processed_total`
- `jobs_failed_total`
- `snapshot_duration_ms`
- `source_errors_total`
- `alerts_sent_total`
- `alerts_suppressed_total`
- `telegram_delivery_failures_total`
- `entity_lag_seconds`

### 16.3. Self-monitoring

The service itself should eventually be monitored for:
- scheduler stalled
- workers not consuming
- Telegram API failures
- database latency growth

## 17. Scaling

### 17.1. MVP shape

- 1 backend instance
- 1 scheduler
- 1-2 worker processes
- 1 PostgreSQL
- 1 Redis

### 17.2. Horizontal growth

As usage grows:
- multiple backend instances
- dedicated worker pools by domain
- concurrency limits per source
- lease-based job claims

### 17.3. Snapshot retention

If snapshot volume grows:
- partition snapshot tables
- apply retention policies
- keep long-term aggregates separately from raw state history

## 18. Deployment model

### 18.1. MVP deployment

```mermaid
flowchart TD
    subgraph app["Application Host"]
        bot["Bot + API"]
        worker["Workers"]
        scheduler["Scheduler"]
    end

    subgraph data["Data Layer"]
        pg["PostgreSQL"]
        redis["Redis"]
    end

    bot --> pg
    bot --> redis
    worker --> pg
    worker --> redis
    scheduler --> redis
```

### 18.2. Containers

- `bot`
- `api`
- `worker`
- `postgres`
- `redis`

### 18.3. Runtime options

- Docker Compose for MVP
- later: Kubernetes, Nomad, ECS, or another orchestrated environment

## 19. Repository structure

Recommended shape:

```text
app/
  bot/
    handlers/
    keyboards/
    states/
  api/
    routes/
    schemas/
  core/
  db/
    models/
  domain/
  integrations/
    monad/
  notifications/
  services/
  workers/
docs/
  telegram-bot-spec.md
  technical-architecture.md
```

## 20. API contracts

### 20.1. Create watch

`POST /v1/watches`

```json
{
  "network": "mainnet",
  "label": "My validator",
  "entity_type": "validator",
  "validator_id": 128
}
```

### 20.2. Create alert rule

`POST /v1/alert-rules`

```json
{
  "entity_id": "uuid",
  "alert_type": "validator_total_stake_drop",
  "threshold_percent_numeric": 5,
  "cooldown_seconds": 1800,
  "severity": "warning"
}
```

### 20.3. Get watch status

`GET /v1/watches/{id}/status`

```json
{
  "entity_id": "uuid",
  "entity_type": "validator",
  "network": "mainnet",
  "status": "ok",
  "last_checked_at": "2026-04-16T10:30:00Z",
  "summary": {
    "validator_id": 128,
    "total_stake": "1250000.00",
    "delegator_count": 482,
    "in_consensus_set": true
  }
}
```

## 21. Delivery roadmap

### Stage 1

- project scaffold
- DB schema
- Telegram bot skeleton
- `/start`, `/add`, `/list`
- entity resolver

### Stage 2

- RPC client
- RPC monitor
- offline / lag / version alerts
- scheduler and snapshot persistence

### Stage 3

- staking reader
- validator monitor
- delegator monitor
- diff-based staking event generation

### Stage 4

- notification engine
- recovery logic
- cooldown and quiet hours
- observability improvements

## 22. Key decisions worth preserving

- keep watch grouping support from the start;
- normalize snapshots before diffing;
- centralize reference network state;
- use stable `event_key` values for idempotency;
- keep monitoring and delivery concerns separated.

## 23. Reference links

- [Monad Staking Overview](https://docs.monad.xyz/reference/staking/overview)
- [Monad JSON-RPC API Reference](https://docs.monad.xyz/reference/json-rpc/api)
- [Monad Upgrade Instructions](https://docs.monad.xyz/node-ops/upgrade-instructions)
- [Monad Changelog](https://docs.monad.xyz/developer-essentials/changelog)
- [gmonads Public API](https://www.gmonads.com/api)
