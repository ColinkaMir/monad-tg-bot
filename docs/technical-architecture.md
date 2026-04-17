# Техническая архитектура Telegram-бота для мониторинга Monad

## 1. Цель документа

Этот документ переводит продуктовое ТЗ в инженерную архитектуру:

- какие сервисы и модули нужны;
- как хранить сущности и состояние;
- как читать данные из Monad;
- как вычислять алерты;
- как масштабировать систему без дублей и спама.

Документ рассчитан на MVP с учетом расширения в сторону:

- private node agent;
- web dashboard;
- multi-tenant мониторинга;
- платных тарифов и командных аккаунтов.

## 2. Архитектурные принципы

### 2.1. Source of truth

Для on-chain и staking-состояния приоритетный источник:

- Monad JSON-RPC;
- staking precompile через `eth_call`.

Для release/update-событий:

- официальные Monad upgrade instructions;
- официальный changelog.

Для enrichment и fallback:

- explorer/indexer;
- gmonads public API;
- иные community APIs.

### 2.2. Event-driven поверх polling

В MVP система работает по модели:

- периодический сбор снэпшотов;
- дифф текущего и предыдущего состояния;
- генерация доменных событий;
- фильтрация по правилам пользователя;
- отправка Telegram-уведомлений.

### 2.3. Разделение доменов

Система делится на три предметных потока:

- `rpc_monitoring`
- `validator_monitoring`
- `staking_monitoring`

Они используют разные идентификаторы, но могут связываться в одну логическую карточку пользователя.

### 2.4. Идемпотентность

Система обязана:

- не дублировать одинаковые события;
- уметь безопасно повторять failed jobs;
- хранить ключи дедупликации;
- отправлять recovery-уведомления только после подтвержденного восстановления.

## 3. Контекст системы

```mermaid
flowchart LR
    user["Telegram User"] --> tg["Telegram Bot"]
    tg --> api["Control API / Bot Backend"]
    api --> db["PostgreSQL"]
    api --> redis["Redis / Queue"]

    redis --> scheduler["Scheduler"]
    redis --> workers["Monitoring Workers"]
    workers --> rpc["Monad RPC / Staking Precompile"]
    workers --> ext["Explorer / gmonads / Changelog"]

    workers --> db
    workers --> notifier["Notification Engine"]
    notifier --> tg
```

## 4. Высокоуровневая схема компонентов

### 4.1. Telegram Bot Layer

Отвечает за:

- прием команд и callback queries;
- FSM-диалоги;
- отображение статуса подписок;
- настройку правил алертов;
- доставку уведомлений.

Рекомендуемый стек:

- `aiogram` 3.x

### 4.2. Control API

Отвечает за:

- CRUD над подписками;
- валидацию сущностей;
- резолв пользовательского ввода;
- управление alert rules;
- выдачу текущего статуса;
- внутренние API для workers и notifier.

Рекомендуемый стек:

- `FastAPI`

### 4.3. Scheduler

Отвечает за:

- планирование проверок по типам сущностей;
- распределение задач по очередям;
- requeue failed jobs;
- rate limiting по источникам данных.

Для MVP допускаются 2 варианта:

- `APScheduler` внутри backend-процесса;
- `Celery Beat` / периодические задачи через Redis.

Рекомендация:

- если нужен быстрый запуск, начать с `APScheduler`;
- если ожидается рост нагрузки и несколько worker-процессов, переходить на `Celery + Redis`.

### 4.4. Monitoring Workers

Асинхронные процессы, которые:

- читают задания из очереди;
- обращаются к Monad RPC / staking precompile;
- строят normalized snapshot;
- сравнивают snapshot с предыдущим;
- генерируют доменные события.

Типы worker-очередей:

- `rpc_health_queue`
- `validator_state_queue`
- `delegator_state_queue`
- `upgrade_watch_queue`
- `notify_queue`

### 4.5. Diff Engine

Логика сравнения состояний:

- текущее состояние;
- предыдущее состояние;
- доменные правила изменения;
- suppression / cooldown.

Diff engine должен быть отдельным прикладным модулем, а не размазан по workers.

### 4.6. Notification Engine

Отвечает за:

- рендеринг уведомлений;
- дедупликацию отправок;
- Telegram retry policy;
- поддержание cooldown;
- отправку recovery-событий.

## 5. Рекомендуемый стек

### 5.1. Язык и backend

- Python 3.11+
- `FastAPI`
- `aiogram`
- `SQLAlchemy 2.x`
- `Alembic`
- `httpx`
- `pydantic`

### 5.2. Хранение и очередь

- `PostgreSQL`
- `Redis`

### 5.3. Джобы

- MVP: `APScheduler`
- Scale-ready: `Celery` или `RQ`

### 5.4. Observability

- `structlog` или стандартный JSON logging
- `Prometheus` metrics
- `Sentry`

## 6. Логическая модель сущностей

### 6.1. Почему нужен не один id

Для одного пользователя может существовать одна "карточка мониторинга", включающая:

- валидатор по `validatorId`;
- делегатор по `address`;
- нода по `rpc_url`.

Поэтому архитектура должна хранить не просто list of watches, а поддерживать grouping.

### 6.2. Основные доменные сущности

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

## 7. Модель данных

Ниже приведена рекомендуемая структура таблиц для MVP+.

### 7.1. users

- `id` UUID PK
- `telegram_user_id` bigint unique
- `username` text nullable
- `language_code` text nullable
- `timezone` text default `UTC`
- `is_active` boolean
- `created_at` timestamptz
- `updated_at` timestamptz

### 7.2. telegram_chats

- `id` UUID PK
- `user_id` UUID FK users.id
- `telegram_chat_id` bigint unique
- `chat_type` text
- `is_active` boolean
- `created_at` timestamptz

### 7.3. watch_groups

Логическая карточка наблюдения.

- `id` UUID PK
- `user_id` UUID FK users.id
- `network` text
- `label` text
- `description` text nullable
- `is_active` boolean
- `created_at` timestamptz
- `updated_at` timestamptz

Пример:

- `label = "My Monad Validator"`
- внутри группы живут 3 сущности: validator, delegator, rpc

### 7.4. watched_entities

- `id` UUID PK
- `watch_group_id` UUID FK watch_groups.id nullable
- `user_id` UUID FK users.id
- `entity_type` text
- `network` text
- `label` text nullable
- `validator_id` numeric nullable
- `address` text nullable
- `rpc_url` text nullable
- `source_meta_json` jsonb
- `status` text
- `last_checked_at` timestamptz nullable
- `last_ok_at` timestamptz nullable
- `check_interval_seconds` integer
- `is_active` boolean
- `created_at` timestamptz
- `updated_at` timestamptz

Индексы:

- unique partial на `(network, validator_id, user_id)` where `validator_id is not null`
- unique partial на `(network, address, user_id)` where `address is not null`
- unique partial на `(network, rpc_url, user_id)` where `rpc_url is not null`
- индекс на `(entity_type, status, last_checked_at)`

### 7.5. alert_rules

- `id` UUID PK
- `user_id` UUID FK users.id
- `entity_id` UUID FK watched_entities.id
- `alert_type` text
- `severity` text
- `is_enabled` boolean
- `cooldown_seconds` integer
- `threshold_value_numeric` numeric nullable
- `threshold_percent_numeric` numeric nullable
- `threshold_text` text nullable
- `config_json` jsonb
- `created_at` timestamptz
- `updated_at` timestamptz

Примеры `alert_type`:

- `rpc_offline`
- `rpc_lag`
- `rpc_outdated_version`
- `validator_left_consensus_set`
- `validator_total_stake_drop`
- `delegation_changed`
- `withdrawal_matured`
- `rewards_threshold_reached`

### 7.6. entity_snapshots

- `id` UUID PK
- `entity_id` UUID FK watched_entities.id
- `snapshot_type` text
- `collected_at` timestamptz
- `block_number` numeric nullable
- `epoch_number` numeric nullable
- `payload_json` jsonb
- `payload_hash` text
- `source_name` text
- `source_latency_ms` integer nullable
- `is_success` boolean
- `error_code` text nullable
- `error_message` text nullable

Индексы:

- `(entity_id, collected_at desc)`
- `(entity_id, payload_hash)`

### 7.7. domain_events

Сырые доменные события после diff, до применения пользовательских правил.

- `id` UUID PK
- `entity_id` UUID FK watched_entities.id
- `watch_group_id` UUID FK watch_groups.id nullable
- `event_type` text
- `event_key` text unique
- `severity` text
- `state` text
- `title` text
- `body` text
- `previous_payload_json` jsonb nullable
- `current_payload_json` jsonb
- `occurred_at` timestamptz
- `resolved_at` timestamptz nullable
- `created_at` timestamptz

`event_key` нужен для идемпотентности, например:

- `rpc_offline:entity_id:status_from_up_to_down:2026-04-16T10:31`
- `delegation_changed:entity_id:validator_128:block_123456`

### 7.8. alert_deliveries

- `id` UUID PK
- `event_id` UUID FK domain_events.id
- `alert_rule_id` UUID FK alert_rules.id
- `telegram_chat_id` bigint
- `delivery_key` text unique
- `status` text
- `attempts` integer
- `telegram_message_id` bigint nullable
- `sent_at` timestamptz nullable
- `created_at` timestamptz

### 7.9. source_health

Техническая таблица для мониторинга источников.

- `id` UUID PK
- `source_name` text
- `network` text
- `status` text
- `last_ok_at` timestamptz
- `last_error_at` timestamptz nullable
- `error_message` text nullable
- `updated_at` timestamptz

### 7.10. job_leases

Для безопасной работы нескольких worker-процессов.

- `id` UUID PK
- `job_type` text
- `entity_id` UUID nullable
- `lease_key` text unique
- `leased_until` timestamptz
- `worker_id` text
- `created_at` timestamptz
- `updated_at` timestamptz

## 8. Нормализованные типы снапшотов

Чтобы diff engine был стабильным, каждый reader должен возвращать normalized payload.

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

## 9. Сервисные модули

### 9.1. `entity_resolver`

Задачи:

- определить тип пользовательского ввода;
- нормализовать адрес / URL;
- извлечь `validatorId` из текста или explorer URL;
- проверить минимальную валидность сущности.

Интерфейс:

- `resolve_input(raw_text, network) -> ResolvedEntityCandidate`

### 9.2. `rpc_client`

Обертка над Monad JSON-RPC:

- `eth_blockNumber`
- `eth_syncing`
- `web3_clientVersion`
- `eth_chainId`
- дополнительные методы при необходимости

Требования:

- timeout;
- retry with backoff;
- structured errors;
- latency measurement.

### 9.3. `staking_reader`

Обертка над staking precompile.

Функции:

- `get_validator(validator_id)`
- `get_delegator(validator_id, address)`
- `get_delegations(address, start_validator_id)`
- `get_delegators(validator_id, start_delegator)`
- `get_withdrawal_request(validator_id, address, withdraw_id)`

Важный нюанс:

- методы чтения здесь работают через `CALL`/`eth_call`, а не через локальную модель SQL.

### 9.4. `validator_monitor`

Собирает validator snapshot и вычисляет:

- membership в execution/consensus/snapshot set;
- изменение total stake;
- изменение числа делегаторов;
- performance decline;
- risk signals.

### 9.5. `delegator_monitor`

Собирает delegator snapshot и вычисляет:

- новые делегации;
- изменение сумм;
- undelegation;
- maturity withdrawal;
- rewards delta;
- compound-related изменения.

### 9.6. `rpc_monitor`

Собирает RPC snapshot и вычисляет:

- online/offline;
- lag vs reference network height;
- syncing status;
- version mismatch;
- chain mismatch.

### 9.7. `reference_network_state`

Отдельный модуль, который хранит эталонный network state:

- latest known block;
- latest known epoch;
- required client version;
- release metadata.

Это нужно, чтобы не дергать внешние источники для каждого watched RPC отдельно.

### 9.8. `diff_engine`

На вход:

- `previous_snapshot`
- `current_snapshot`
- `entity_type`

На выход:

- список `DomainEventDraft`

### 9.9. `rule_evaluator`

Применяет пользовательские настройки:

- пороги;
- cooldown;
- quiet hours;
- only increase / only decrease;
- threshold in MON;
- threshold in percent.

### 9.10. `notification_renderer`

Формирует:

- title;
- body;
- inline keyboard;
- severity marker;
- recovery message.

## 10. Потоки данных

### 10.1. Добавление нового объекта

```mermaid
sequenceDiagram
    participant U as User
    participant B as Telegram Bot
    participant API as Control API
    participant R as Entity Resolver
    participant DB as PostgreSQL

    U->>B: /add + input
    B->>API: create draft entity
    API->>R: resolve input
    R-->>API: entity candidate
    API->>DB: save watched_entity
    API-->>B: confirmation + default alerts
```

### 10.2. Проверка RPC

```mermaid
sequenceDiagram
    participant S as Scheduler
    participant W as RPC Worker
    participant RPC as Monad RPC
    participant DB as PostgreSQL
    participant D as Diff Engine
    participant N as Notification Engine

    S->>W: check entity
    W->>RPC: eth_blockNumber / eth_syncing / web3_clientVersion
    RPC-->>W: rpc state
    W->>DB: save snapshot
    W->>D: compare previous/current
    D-->>W: domain events
    W->>N: enqueue matched events
```

### 10.3. Проверка делегатора

```mermaid
sequenceDiagram
    participant S as Scheduler
    participant W as Delegator Worker
    participant ST as Staking Reader
    participant DB as PostgreSQL
    participant D as Diff Engine
    participant N as Notification Engine

    S->>W: check delegator entity
    W->>ST: getDelegations(address, startValId)
    W->>ST: getWithdrawalRequest(...)
    ST-->>W: staking state
    W->>DB: save normalized snapshot
    W->>D: compare previous/current
    D-->>W: delegation events
    W->>N: enqueue notifications
```

## 11. Планировщик и очереди

### 11.1. Частоты опроса

- `rpc`: 30-60 секунд
- `validator`: 60-300 секунд
- `delegator`: 120-600 секунд
- `upgrade metadata`: 900-3600 секунд

### 11.2. Job strategy

Для каждого `watched_entity` scheduler создает lightweight job:

- `job_type`
- `entity_id`
- `scheduled_at`
- `priority`

При росте нагрузки удобно переходить на модель:

- scheduler только выставляет due jobs;
- workers atomically claim jobs;
- lease ограничивает параллельную двойную обработку одной сущности.

### 11.3. Backpressure

Если источник деградирует:

- уменьшаем частоту опроса;
- выставляем `source_health = degraded`;
- временно не отправляем ложные массовые offline alerts;
- используем quorum/fallback источники для подтверждения.

## 12. Reference network state

Чтобы корректно считать `lag`, нужен отдельный эталон состояния сети.

### 12.1. Что хранить

- `network`
- `reference_block_number`
- `reference_epoch`
- `required_client_version`
- `release_url`
- `release_published_at`
- `updated_at`

### 12.2. Источники

- официальный RPC для latest block;
- официальный changelog / upgrade instructions для required version;
- community API как резервный reference block source.

### 12.3. Почему это отдельно

Без общего reference state система будет:

- многократно дергать один и тот же upstream;
- по-разному считать lag для разных пользователей;
- хуже масштабироваться.

## 13. Детектор событий

### 13.1. RPC events

Сравнение:

- `is_online`
- `block_number`
- `is_syncing`
- `client_version`
- `chain_id`

События:

- `rpc_offline`
- `rpc_recovered`
- `rpc_lag_started`
- `rpc_lag_resolved`
- `rpc_version_mismatch`
- `rpc_syncing_started`
- `rpc_syncing_resolved`
- `rpc_chain_mismatch`

### 13.2. Validator events

Сравнение:

- membership по сетам;
- `status`;
- `total_stake`;
- `delegator_count`;
- `success_rate_24h`;
- `proposals_missed_24h`.

События:

- `validator_entered_consensus_set`
- `validator_left_consensus_set`
- `validator_entered_execution_set`
- `validator_left_execution_set`
- `validator_total_stake_increase`
- `validator_total_stake_drop`
- `validator_delegator_count_changed`
- `validator_performance_degraded`

### 13.3. Delegator events

Сравнение:

- `delegations[]`
- `withdrawals[]`
- `total_rewards_claimable`

События:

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

## 14. Правила тишины и антиспам

### 14.1. Cooldown

Каждый `alert_rule` содержит cooldown. Например:

- `rpc_offline`: 10 минут
- `lag`: 5 минут
- `stake_drop`: 30 минут

### 14.2. Recovery logic

Если было отправлено:

- `rpc_offline`

то после устойчивого восстановления отправляем:

- `rpc_recovered`

Требование:

- recovery нельзя слать мгновенно после одного успешного ping;
- нужен configurable grace period.

### 14.3. Quiet hours

События во время quiet hours:

- либо буферизуются;
- либо отправляются только если `severity=critical`.

### 14.4. Digest mode

Для future phase:

- группировать мелкие stake changes;
- слать сводку раз в N часов.

## 15. Обработка ошибок

### 15.1. Сетевые ошибки

Для RPC и внешних APIs:

- timeout;
- retry 2-3 раза;
- exponential backoff;
- circuit breaker на источник.

### 15.2. Неконсистентность данных

Если snapshot невалиден:

- не генерировать бизнес-событие;
- сохранить failed snapshot;
- увеличить error counter;
- при превышении порога создать internal alert.

### 15.3. Массовая деградация upstream

Если официальный RPC недоступен:

- не помечать все пользовательские RPC как упавшие автоматически;
- вначале проверить источник reference state;
- при необходимости активировать fallback provider.

## 16. Безопасность

### 16.1. Что нельзя хранить

- приватные ключи;
- seed phrases;
- bearer tokens пользователя без необходимости.

### 16.2. Что валидировать

- `rpc_url` должен быть валидным `http/https`;
- адреса должны быть checksum-normalized;
- текстовые поля должны чиститься от control chars;
- Telegram callback payload должен быть подписан или проверяться по внутреннему state.

### 16.3. Secrets

Через env vars / secret manager:

- `TELEGRAM_BOT_TOKEN`
- `DATABASE_URL`
- `REDIS_URL`
- `SENTRY_DSN`

## 17. Наблюдаемость

### 17.1. Логи

Каждый лог должен содержать:

- `trace_id`
- `worker_id`
- `entity_id`
- `entity_type`
- `network`
- `source_name`
- `latency_ms`
- `result`

### 17.2. Метрики

Нужны метрики:

- `jobs_processed_total`
- `jobs_failed_total`
- `snapshot_duration_ms`
- `source_errors_total`
- `alerts_sent_total`
- `alerts_suppressed_total`
- `telegram_delivery_failures_total`
- `entity_lag_seconds`

### 17.3. Алерты на сам сервис

Нужно мониторить уже сам бот:

- воркеры не обрабатывают очередь;
- Telegram API отвечает ошибками;
- DB latency растет;
- scheduler перестал выдавать jobs.

## 18. Масштабирование

### 18.1. Вертикально

На MVP достаточно:

- 1 backend instance
- 1 scheduler
- 1-2 worker processes
- 1 PostgreSQL
- 1 Redis

### 18.2. Горизонтально

При росте:

- несколько bot/backend instances за load balancer;
- отдельные worker pools на `rpc`, `validator`, `delegator`;
- lease-based job claiming;
- ограничение concurrency per source.

### 18.3. Партиционирование

Если вырастет объем snapshots:

- партиционировать `entity_snapshots` по месяцу или по `entity_type`;
- удалять старые raw snapshots по retention policy;
- хранить long-term aggregates отдельно.

## 19. Развертывание

### 19.1. MVP deployment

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

### 19.2. Контейнеры

- `bot-api`
- `worker`
- `scheduler`
- `postgres`
- `redis`

### 19.3. Runtime

Подойдут:

- Docker Compose для MVP
- позже Kubernetes / Nomad / ECS

## 20. Предлагаемая структура репозитория

```text
app/
  bot/
    handlers/
    keyboards/
    middlewares/
    states/
  api/
    routes/
    schemas/
  core/
    config.py
    logging.py
    time.py
  db/
    models/
    repositories/
    migrations/
  domain/
    entities/
    events/
    rules/
    services/
  integrations/
    monad/
      rpc_client.py
      staking_reader.py
      dto.py
    external/
      gmonads_client.py
      changelog_reader.py
  monitors/
    rpc_monitor.py
    validator_monitor.py
    delegator_monitor.py
  workers/
    jobs/
    scheduler.py
    dispatcher.py
  notifications/
    renderer.py
    telegram_sender.py
docs/
  telegram-bot-spec.md
  technical-architecture.md
```

## 21. API-контракты между модулями

### 21.1. Create watch

`POST /v1/watches`

Payload:

```json
{
  "network": "mainnet",
  "label": "My validator",
  "entity_type": "validator",
  "validator_id": 128
}
```

### 21.2. Create rule

`POST /v1/alert-rules`

Payload:

```json
{
  "entity_id": "uuid",
  "alert_type": "validator_total_stake_drop",
  "threshold_percent_numeric": 5,
  "cooldown_seconds": 1800,
  "severity": "warning"
}
```

### 21.3. Get status

`GET /v1/watches/{id}/status`

Response:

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

## 22. Дорожная карта реализации

### 22.1. Stage 1

- поднять каркас проекта;
- реализовать DB schema;
- подключить Telegram bot;
- реализовать `/start`, `/add`, `/list`, `/remove`;
- реализовать `entity_resolver`.

### 22.2. Stage 2

- реализовать `rpc_client`;
- реализовать `rpc_monitor`;
- добавить offline/lag/version alerts;
- добавить scheduler и snapshots.

### 22.3. Stage 3

- реализовать `staking_reader`;
- реализовать `validator_monitor`;
- реализовать `delegator_monitor`;
- включить diff engine по staking events.

### 22.4. Stage 4

- notification engine;
- recovery logic;
- cooldown;
- quiet hours;
- observability;
- admin/internal health endpoints.

## 23. Решения, которые лучше зафиксировать сразу

### 23.1. Grouping model

Нужно поддержать `watch_group`, иначе одна и та же сущность валидатора, адреса и RPC распадется на три независимых подписки и пользователю будет сложнее управлять системой.

### 23.2. Normalized snapshots

Нельзя сравнивать "сырые" payloads из разных источников напрямую. Нужно хранить единый normalized format для `rpc`, `validator`, `delegator`.

### 23.3. Reference state cache

Эталонный block height и required version должны обновляться централизованно, а не вычисляться в каждом worker отдельно.

### 23.4. Event keys

Если не ввести `event_key` с первого дня, система быстро начнет слать дубли при retries и redeploys.

## 24. Открытые вопросы

Их лучше закрыть до начала реализации monitors:

- какой именно официальный RPC или набор RPC будет эталонным для `reference_network_state`;
- нужен ли сразу multi-network режим или сначала только `Monad mainnet`;
- хотим ли в MVP support для групповых Telegram chats;
- будем ли хранить raw staking payload целиком или только normalized state;
- какие retention policy выбрать для snapshots и domain events.

## 25. Опорные источники

- [Monad Staking Overview](https://docs.monad.xyz/reference/staking/overview)
- [Monad JSON-RPC API Reference](https://docs.monad.xyz/reference/json-rpc/api)
- [Monad Upgrade Instructions](https://docs.monad.xyz/node-ops/upgrade-instructions)
- [Monad Changelog](https://docs.monad.xyz/developer-essentials/changelog)
- [gmonads Public API](https://www.gmonads.com/api)
