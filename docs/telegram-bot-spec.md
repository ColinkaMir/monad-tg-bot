# Product Specification: MonatTGbot

## 1. Overview

MonatTGbot is a public Telegram bot for monitoring Monad validators, delegators, and RPC endpoints.

The product gives users a simple Telegram-native workflow for:
- adding a validator, delegator address, or RPC URL to a watchlist;
- choosing which alerts they care about;
- receiving notifications when validator state, staking state, or node health changes.

The product is intended for:
- validator operators;
- delegators;
- infra teams;
- community users who want to watch public validators or RPC endpoints.

## 2. Product goals

- Make Monad monitoring accessible through Telegram without requiring users to constantly check explorers, dashboards, or RPC endpoints manually.
- Combine validator monitoring, staking monitoring, and RPC health monitoring in one tool.
- Support both self-monitoring and third-party public monitoring.
- Allow granular alert customization without making onboarding too complex.

## 3. Non-goals for MVP

- No on-chain transactions from Telegram.
- No custody features.
- No private key or seed phrase handling.
- No full analytics dashboard as part of the first version.

## 4. Watch types

### 4.1. Validator watch

Tracked by:
- `validatorId`

Used for:
- validator activity state;
- execution / consensus / snapshot set membership;
- validator stake changes;
- validator reward-related changes;
- validator performance-related alerts.

### 4.2. Delegator watch

Tracked by:
- `0x...` address

Used for:
- delegation creation and removal;
- stake increase / decrease;
- claimable rewards tracking;
- withdrawal request detection;
- per-validator delegation tracking for a specific delegator.

### 4.3. RPC watch

Tracked by:
- RPC URL

Used for:
- online / offline checks;
- lag against a reference RPC;
- sync state checks;
- client version drift;
- RPC latency and health-related alerts.

### 4.4. Universal input

The bot should accept a raw value and resolve it automatically when possible:
- `validatorId`
- `0x...` address
- `https://...` RPC URL
- validator page links containing a validator id

After resolution, the bot confirms what it understood:
- validator;
- delegator;
- RPC endpoint.

## 5. Why these identifiers

The product should not rely on a single universal identifier.

Monitoring entities map naturally to different identifiers:
- validators use `validatorId`;
- delegators use `address`;
- nodes / public endpoints use `rpc_url`.

This model matches Monad staking and RPC semantics better than forcing one generic id shape.

## 6. User scenarios

### 6.1. Validator operator

The user adds:
- a validator id;
- optionally a public RPC URL.

The user wants alerts for:
- RPC offline;
- RPC lag;
- outdated version;
- validator leaving active sets;
- stake changes;
- delegation changes;
- unusual reward behavior;
- upgrade reminders.

### 6.2. Delegator

The user adds:
- a delegator address.

The user wants alerts for:
- new delegation;
- changed delegation amount;
- undelegation / withdrawal state;
- rewards growth;
- validator state changes affecting the delegator.

### 6.3. Community watcher

The user adds:
- a third-party validator id;
- or a public RPC endpoint.

The user wants:
- public visibility into validator / RPC health;
- total stake movement alerts;
- active set membership changes;
- performance degradation signals.

## 7. Data sources

### 7.1. Primary sources

- Monad JSON-RPC
- Monad staking precompile via `eth_call`
- Monad upgrade instructions
- Monad changelog / official release information

### 7.2. Secondary sources

- explorers
- public indexers
- community dashboards
- public APIs such as gmonads

Rule:
- use official RPC and staking state as the primary source when possible;
- use secondary sources for enrichment, caching, or fallback behavior.

## 8. Alert categories

### 8.1. RPC / node health alerts

- node unavailable
- RPC offline
- RPC errors above threshold
- node lagging behind network by N blocks
- node stuck in syncing mode
- no meaningful block progress for too long
- client version outdated
- mandatory upgrade approaching

### 8.2. Validator alerts

- validator entered execution set
- validator left execution set
- validator entered consensus set
- validator left consensus set
- validator entered snapshot set
- validator status changed
- validator total stake increased
- validator total stake dropped
- validator delegator count changed
- validator reward-related anomaly

### 8.3. Delegator / staking alerts

- new delegation detected
- delegation amount changed
- total delegated amount changed
- undelegation requested
- new withdrawal request detected
- withdrawal became available
- withdrawal changed
- claimable rewards changed
- rewards stalled unexpectedly

## 9. User-configurable alert parameters

### 9.1. Common settings

- enable / disable per alert type
- check frequency
- quiet hours
- language
- network: `mainnet`, `testnet`, `devnet`
- severity: `info`, `warning`, `critical`

### 9.2. RPC-specific

- lag threshold in blocks
- downtime threshold
- response timeout
- expected client version
- expected chain id

### 9.3. Staking-specific

- minimum absolute stake change
- minimum percentage change
- rewards threshold
- validator total stake threshold
- delegator count threshold
- increase-only / decrease-only / both

## 10. Telegram bot UX

### 10.1. Core commands

- `/start`
- `/add`
- `/list`
- `/status`
- `/check`
- `/alerts`
- `/help`

Additional configuration commands may include:
- `/alertset`
- `/alerton`
- `/alertoff`
- `/remove`
- `/pause`
- `/resume`

### 10.2. `/start`

The bot should present a simple entry point:
- watch a validator
- watch a delegator
- watch an RPC endpoint
- view existing watches

### 10.3. `/add`

Expected flow:
1. user sends validator id, address, RPC URL, or validator link
2. bot resolves the entity type
3. bot confirms the parsed entity
4. bot selects or confirms network
5. bot creates watch and default alert rules
6. user can review or customize alerts

### 10.4. `/status`

The bot should show a compact watch summary:
- label
- network
- type
- current status
- last check time
- key metrics
- active alert rules
- latest notable event

## 11. Notification format

Notifications should be short and actionable.

Examples:
- `Validator #128 left the consensus set on Monad mainnet.`
- `RPC offline for 5 minutes: https://example-rpc.xyz`
- `Delegation to validator #128 decreased by 12,500 MON.`
- `Withdrawal #4 for validator #128 is now available.`
- `Client version mismatch: current v0.13.1, expected v0.14.0.`

Each notification should include when relevant:
- event type
- object
- network
- new value
- previous value
- timestamp
- action buttons

## 12. Data model

### 12.1. User

- `id`
- `telegram_user_id`
- `language`
- `timezone`
- `created_at`

### 12.2. WatchedEntity

- `id`
- `user_id`
- `entity_type`
- `network`
- `label`
- `validator_id`
- `address`
- `rpc_url`
- `is_active`
- `created_at`
- `updated_at`

### 12.3. AlertRule

- `id`
- `user_id`
- `entity_id`
- `alert_type`
- `is_enabled`
- `severity`
- `threshold_value`
- `threshold_percent`
- `cooldown_seconds`
- `config_json`

### 12.4. EntitySnapshot

- `id`
- `entity_id`
- `collected_at`
- `payload_json`
- `hash`

### 12.5. DomainEvent

- `id`
- `entity_id`
- `event_type`
- `status`
- `title`
- `message`
- `payload_json`
- `created_at`

### 12.6. DeliveryLog

- `id`
- `alert_event_id`
- `telegram_chat_id`
- `telegram_message_id`
- `delivery_status`
- `sent_at`

## 13. Polling expectations

Suggested default ranges:
- RPC health: every 30-60 seconds
- validator state: every 1-5 minutes
- delegator state: every 2-10 minutes
- upgrade metadata: every 15-60 minutes

## 14. Anti-spam rules

- cooldown per alert type
- deduplication of identical events
- recovery notifications after confirmed recovery
- optional grouping of small stake changes into digests

## 15. Quality requirements

- alerts must be idempotent
- retries must be safe
- checks must be logged
- failed RPC calls should retry with backoff
- source adapters should be replaceable
- false-positive rate should be kept low for critical alerts

## 16. MVP priorities

### MVP

- add validator id, delegator address, and RPC URL
- validator, delegator, and RPC watches
- offline alert
- lag alert
- outdated version alert
- validator active-set alert
- stake change alert
- delegation change alert
- withdrawal-related alert
- rewards threshold alert
- `/start`, `/add`, `/list`, `/status`, `/alerts`

### Phase 2

- grouped digest notifications
- explorer deep links
- trend-based anomaly detection
- multi-user watchlists
- shared public watch pages

### Phase 3

- private node agent
- deeper system metrics
- peer count / service health monitoring
- team workspaces
- web dashboard

## 17. Recommended stack

For a practical MVP:
- Python
- `aiogram`
- `FastAPI`
- `SQLAlchemy`
- `PostgreSQL`
- `Redis`
- `APScheduler` or queue-based workers
- `httpx`

## 18. Reference links

- Monad Staking Overview: https://docs.monad.xyz/reference/staking/overview
- Monad JSON-RPC API Reference: https://docs.monad.xyz/reference/json-rpc/api
- Monad Upgrade Instructions: https://docs.monad.xyz/node-ops/upgrade-instructions
- Monad Changelog: https://docs.monad.xyz/developer-essentials/changelog
- gmonads Public API: https://www.gmonads.com/api
