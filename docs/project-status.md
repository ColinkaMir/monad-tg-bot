# Project Status

Last updated: 2026-04-17

## Overview

MonatTGbot is a working Telegram bot and backend for monitoring Monad validators, delegators, and RPC endpoints.

This repository already contains:
- product specification;
- technical architecture;
- FastAPI backend;
- aiogram bot;
- PostgreSQL models and Alembic migrations;
- monitoring worker;
- Docker deployment assets;
- tested VPS deployment flow.

## Current capabilities

### Entity resolution

The bot can resolve:
- validator ids;
- `0x...` delegator addresses;
- RPC URLs;
- validator links that contain validator ids.

Main file:
- `app/services/entity_resolver.py`

### RPC monitoring

Implemented checks:
- endpoint online / offline;
- lag against a reference RPC;
- client version mismatch;
- sync state;
- latency capture.

Main files:
- `app/services/rpc_monitor.py`
- `app/integrations/monad/rpc_client.py`

### Staking monitoring

Implemented checks:
- validator state reads;
- execution / consensus / snapshot set membership;
- validator stake changes;
- validator unclaimed rewards changes;
- delegator stake changes;
- delegation created / increased / decreased / removed;
- withdrawal detection and withdrawal changes;
- total claimable rewards changes.

Main files:
- `app/services/staking_monitor.py`
- `app/integrations/monad/staking_reader.py`

### Alert rules

Implemented features:
- default rules for new watches;
- enable / disable;
- severity;
- cooldown;
- numeric thresholds;
- percent thresholds;
- minimum severity filter;
- quiet hours;
- Telegram inline rule controls;
- Telegram command-based rule editing.

Main files:
- `app/services/alert_rules.py`
- `app/services/rule_evaluator.py`
- `app/services/alert_rule_editor.py`
- `app/bot/keyboards/alert_rules.py`

### Telegram commands

Current commands:
- `/start`
- `/help`
- `/add`
- `/list`
- `/status`
- `/check`
- `/alerts`
- `/alertset`
- `/alerton`
- `/alertoff`

Main handler:
- `app/bot/handlers/common.py`

## Deployment status

The stack has already been deployed successfully on an Ubuntu VPS with Docker Compose.

Runtime shape:
- PostgreSQL
- Redis
- API
- worker
- Telegram bot

The API health check responds successfully on the deployed environment.

## Current network mode

The current deployment is configured for Monad testnet.

Important runtime settings:
- `DEFAULT_NETWORK=testnet`
- `REFERENCE_RPC_URL=https://testnet-rpc.monad.xyz/`

A public testnet RPC endpoint that was already used successfully for smoke testing:
- `https://rpc.ankr.com/monad_testnet`

## Smoke tests already completed

Completed successfully:
- migrations run cleanly;
- API health check responds;
- reference RPC responds from inside the containers;
- a testnet RPC watch can be created and refreshed successfully;
- lag calculation against the reference RPC works.

## Key fixes already applied

### Docker networking on VPS

Docker networking initially failed because of iptables backend mismatch on the server.
The deployed server was corrected to use legacy iptables so Docker networking works normally.

### Migration dependency

The migration container initially failed because `psycopg2` was missing.
The project now includes:

```toml
psycopg2-binary>=2.9.10,<3.0.0
```

### Docker env template

`prod.env.example` was fixed so bundled Docker services use:
- `postgres`
- `redis`

instead of localhost addresses.

### Bot network selection

Telegram-created watches now use `DEFAULT_NETWORK` from environment instead of being hardcoded to `mainnet`.

## Current rough edges

- the bot is functional but still needs UX polish;
- explicit in-chat network selection is still a future improvement;
- current default deployment focus is testnet;
- public RPC use is fine for testing but production-grade monitoring may later need more reliable dedicated endpoints.

## Suggested next steps

1. Run a live Telegram smoke test:
   - `/start`
   - `/add https://rpc.ankr.com/monad_testnet`
   - `/list`
   - `/check <watch_id>`
   - `/alerts <watch_id>`

2. Verify end-to-end notification delivery for real alert events.

3. Improve onboarding and bot message polish.

4. Add explicit user-facing network selection.

5. Harden the production deployment story for long-term monitoring use.
