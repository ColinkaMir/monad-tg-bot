# ТЗ: Telegram-бот для мониторинга нод, валидаторов и стейкинга в Monad

## 1. Назначение продукта

Создать общедоступного Telegram-бота, который позволяет пользователям отслеживать:

- собственные и чужие валидаторы Monad;
- собственные и чужие публичные ноды / RPC endpoints;
- события, связанные со стейкингом, делегированием и изменением состояния делегаций;
- техническое состояние ноды и риски для валидатора.

Бот должен быть полезен:

- валидаторам;
- делегаторам;
- командам инфраструктуры;
- пользователям, которые хотят наблюдать за чужими валидаторами или нодами.

## 2. Цели

- Дать простой Telegram-интерфейс для подписки на алерты без необходимости вручную мониторить explorer, RPC и node announcements.
- Объединить технический мониторинг ноды и продуктовый мониторинг стейкинга в одном инструменте.
- Позволить пользователю отслеживать как свой объект, так и чужой публичный валидатор/адрес.
- Поддержать как минимальный публичный сценарий без доступа к серверу, так и расширенный сценарий с RPC endpoint.

## 3. Не-цели первой версии

- Не выполняем on-chain транзакции из Telegram-бота.
- Не храним приватные ключи пользователей.
- Не берем на себя роль кошелька или кастодиального сервиса.
- Не строим полноценную аналитическую панель внутри Telegram mini app в MVP.

## 4. Что пользователь может добавить в бот

Бот должен поддерживать несколько типов отслеживаемых сущностей.

### 4.1. Validator Watch

Отслеживание валидатора по `validatorId`.

Используется для:

- статуса валидатора;
- активности в валидаторских сетах;
- stake-related событий;
- изменений делегаций;
- performance-алертов.

### 4.2. Delegator Watch

Отслеживание делегатора по `address` (`0x...`).

Используется для:

- контроля собственных делегаций;
- изменений stake;
- накопления rewards;
- появления pending undelegation / withdrawal;
- статуса конкретных позиций делегатора по валидаторам.

### 4.3. Node / RPC Watch

Отслеживание ноды по публичному `RPC URL` или health endpoint.

Используется для:

- доступности ноды;
- проверки sync status;
- отставания от сети;
- проверки версии клиента;
- технических health-check алертов.

### 4.4. Universal Input

На этапе UX бот должен принимать "что угодно" и пытаться распознать сущность:

- `validatorId`;
- `0x...` address;
- `https://...` RPC URL;
- ссылку на explorer / validator page.

После распознавания бот показывает пользователю, что именно он добавляет:

- "Это валидатор";
- "Это адрес делегатора";
- "Это RPC endpoint".

## 5. Почему именно такие идентификаторы

Для Monad staking базовой сущностью является `validatorId`. Официальная документация по staking precompile использует `delegate(validatorId)`, `getValidator(validatorId)`, `getDelegator(validatorId, address)`, `getDelegations(address, startValId)`, `getDelegators(validatorId, startDelegator)` и `getWithdrawalRequest(validatorId, address, withdrawId)`.

Вывод для продукта:

- для валидаторских и stake-алертов основной идентификатор: `validatorId`;
- для отслеживания делегатора основной идентификатор: `0x-адрес`;
- для технического health-monitoring основной идентификатор: `RPC URL`.

## 6. Основные пользовательские сценарии

### 6.1. Валидатор хочет следить за своей нодой

Пользователь добавляет:

- `validatorId`;
- публичный `RPC URL`.

Выбирает алерты:

- offline;
- lag;
- outdated version;
- inactive validator;
- stake changes;
- delegation changes;
- rewards anomalies;
- upgrade reminders.

### 6.2. Делегатор хочет следить за своей позицией

Пользователь добавляет:

- `0x-адрес`.

Опционально:

- фильтр по одному или нескольким `validatorId`.

Выбирает алерты:

- новая делегация;
- изменение суммы делегации;
- undelegate;
- matured withdrawal;
- rewards growth;
- compound executed;
- validator status changed.

### 6.3. Пользователь хочет следить за чужим валидатором

Пользователь добавляет:

- `validatorId`.

Выбирает алерты:

- active/inactive;
- рост/падение total stake;
- приток/отток делегаторов;
- performance degradation;
- missed proposal / low success;
- выпадение из active set.

## 7. Источники данных

### 7.1. Официальные и приоритетные источники

- Monad staking precompile через RPC `eth_call`
- Monad JSON-RPC
- Monad upgrade instructions / announcements
- Официальный changelog Monad

### 7.2. Дополнительные публичные источники

- explorer / indexer
- gmonads public API
- другие community dashboards

Правило:

- если сигнал можно получить из официального RPC или staking precompile, используем его как основной источник;
- индексеры и dashboards используем как вспомогательный слой для кэша, обогащения и fallback.

## 8. Алерты: технический мониторинг ноды

### 8.1. Базовые алерты

- Нода недоступна.
- RPC перестал отвечать.
- RPC отвечает с ошибкой выше допустимого порога.
- Нода отстает от сети на `N` блоков.
- Нода находится в состоянии `eth_syncing`.
- Слишком долго нет прогресса по блочной высоте.
- Версия клиента устарела.
- Приближается обязательное обновление / релиз / revision.

### 8.2. Дополнительные алерты

- Chain ID не совпадает с ожидаемой сетью.
- Нода переключилась на неожиданную сеть.
- Слишком частые временные падения RPC.
- Высокая задержка ответа RPC.
- Peer count ниже порога.
- Частые рестарты сервиса.
- Нода "жива", но отдает явно неактуальные данные.

### 8.3. Доступность по источнику

Публичный RPC достаточен для:

- online/offline;
- `eth_blockNumber`;
- `eth_syncing`;
- `web3_clientVersion`;
- chain/network validation.

Для peer count, systemd health, CPU, RAM, disk потребуется отдельный агент или приватный exporter. Это не входит в MVP, но должно быть предусмотрено архитектурно.

## 9. Алерты: валидатор

### 9.1. Статус и сеть

- Валидатор появился в execution set.
- Валидатор выпал из execution set.
- Валидатор появился в consensus set.
- Валидатор пропал из consensus set.
- Валидатор появился в snapshot set.
- Валидатор сменил статус активности.
- Валидатор перестал предлагать блоки.
- Success rate опустился ниже порога.
- Пропущено слишком много proposals / rounds за период.

### 9.2. Stake-related

- Total stake вырос выше порога.
- Total stake упал ниже порога.
- Изменение total stake на `X%` за период.
- Резкий приток делегаций.
- Резкий отток делегаций.
- Изменилось число делегаторов.
- Валидатор приблизился к порогу выхода из active stake criteria.
- Валидатор пересек порог участия в active set.

### 9.3. Reward/performance

- Доходность валидатора заметно снизилась относительно baseline.
- Награды за период аномально низкие.
- Доля предложенных блоков снизилась.

## 10. Алерты: делегатор / стейкинг / делегации

Это обязательный блок функционала.

### 10.1. По делегатору

- Пользователь впервые делегировал в новый валидатор.
- Изменилась сумма делегации по валидатору.
- Изменилась суммарная делегация адреса.
- Выполнен `undelegate`.
- Появился новый pending withdrawal request.
- Withdrawal стал доступен для вывода.
- Withdrawal был исполнен.
- Rewards выросли выше заданного порога.
- Rewards не меняются подозрительно долго.
- Выполнен `compound`.
- Делегация упала ниже пользовательского минимального значения.
- Делегация выросла выше пользовательского порога.

### 10.2. По конкретной связке delegator + validator

- Изменилась активная stake-позиция.
- Изменилась pending stake-позиция на следующий epoch.
- Изменилась pending undelegation.
- Изменилась сумма claimable rewards.
- Появился новый `withdrawId`.
- Withdrawal request изменил статус.

### 10.3. По валидатору как объекту делегирования

- У валидатора существенно изменился общий stake.
- Валидатор выпал из активного набора, а пользователь продолжает быть в нем делегирован.
- У валидатора резко ухудшился performance profile.
- Валидатор стал рискованным для делегирования по заданным правилам.

## 11. Что считать "изменением стейка"

В системе должна быть четкая модель типов изменений.

### 11.1. Типы stake-событий

- `delegate_created`
- `delegate_increased`
- `delegate_decreased`
- `undelegate_requested`
- `withdrawal_pending`
- `withdrawal_matured`
- `withdrawal_executed`
- `rewards_claimable_changed`
- `rewards_claimed`
- `rewards_compounded`
- `validator_total_stake_changed`
- `delegator_count_changed`

### 11.2. Логика детекта

События определяются сравнением текущего снэпшота и предыдущего:

- stake amount;
- pending stake;
- pending unstake;
- rewards;
- list of delegations;
- list of withdrawal requests;
- validator set membership;
- aggregate validator stake.

## 12. Параметры алертов, которые пользователь может настроить

### 12.1. Общие настройки

- включить / выключить конкретный алерт;
- частота проверки;
- quiet hours;
- язык уведомлений;
- сеть: `mainnet` / `testnet` / `devnet`;
- severity: info / warning / critical.

### 12.2. Для ноды

- lag threshold в блоках;
- downtime threshold в минутах;
- response timeout;
- expected client version;
- expected chain id.

### 12.3. Для стейкинга

- минимальное изменение суммы делегации в MON;
- минимальное изменение в процентах;
- порог rewards;
- порог total stake валидатора;
- порог изменения числа делегаторов;
- подписка только на increase / only decrease / both.

## 13. Команды и UX Telegram-бота

### 13.1. Основные команды

- `/start` — приветствие и выбор сценария.
- `/add` — добавить объект наблюдения.
- `/list` — список моих объектов наблюдения.
- `/alerts` — настройка алертов.
- `/status` — текущий статус объекта.
- `/pause` — временно отключить уведомления.
- `/resume` — включить уведомления обратно.
- `/remove` — удалить объект наблюдения.
- `/help` — помощь.

### 13.2. Сценарий `/start`

Бот предлагает кнопки:

- Следить за валидатором
- Следить за нодой / RPC
- Следить за делегатором
- Посмотреть мои подписки

### 13.3. Сценарий `/add`

Шаг 1:

- бот просит вставить `validatorId`, `0x-address`, `RPC URL` или ссылку.

Шаг 2:

- бот распознает тип сущности и показывает превью.

Шаг 3:

- бот предлагает выбрать сеть.

Шаг 4:

- бот показывает список подходящих алертов.

Шаг 5:

- пользователь задает пороги.

Шаг 6:

- бот подтверждает создание подписки.

### 13.4. Карточка статуса

По команде `/status` бот должен уметь показать краткую карточку:

- имя / label;
- сеть;
- тип объекта;
- текущий статус;
- последняя проверка;
- ключевые показатели;
- активные алерты;
- последнее изменение.

## 14. Формат уведомлений

Уведомления должны быть короткими и actionable.

Примеры:

- `Validator #128 dropped out of consensus set on Monad mainnet.`
- `RPC offline for 5 minutes: https://example-rpc.xyz`
- `Your delegation to validator #128 decreased by 12,500 MON.`
- `Withdrawal #4 for validator #128 is now available to withdraw.`
- `Client version mismatch: current v0.13.1, expected v0.14.0.`

Каждое уведомление должно содержать:

- тип события;
- объект;
- сеть;
- новое значение;
- прошлое значение, если применимо;
- timestamp;
- кнопки действий.

### 14.1. Кнопки в уведомлении

- Открыть статус
- Изменить пороги
- Отключить этот алерт
- Открыть explorer

## 15. Модель данных

### 15.1. User

- `id`
- `telegram_user_id`
- `language`
- `timezone`
- `created_at`

### 15.2. WatchedEntity

- `id`
- `user_id`
- `entity_type` = `validator | delegator | rpc`
- `network`
- `label`
- `validator_id` nullable
- `address` nullable
- `rpc_url` nullable
- `is_active`
- `created_at`
- `updated_at`

### 15.3. AlertRule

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

### 15.4. EntitySnapshot

- `id`
- `entity_id`
- `collected_at`
- `payload_json`
- `hash`

### 15.5. AlertEvent

- `id`
- `entity_id`
- `alert_rule_id`
- `event_type`
- `status` = `new | sent | suppressed | resolved`
- `title`
- `message`
- `payload_json`
- `created_at`

### 15.6. DeliveryLog

- `id`
- `alert_event_id`
- `telegram_chat_id`
- `telegram_message_id`
- `delivery_status`
- `sent_at`

## 16. Архитектура продукта

### 16.1. Компоненты

- Telegram Bot API слой
- Backend API / workers
- Polling scheduler
- State diff engine
- Notification engine
- DB
- RPC/indexer adapters

### 16.2. Логические модули

- `entity_resolver`
- `network_client`
- `staking_reader`
- `validator_monitor`
- `delegator_monitor`
- `rpc_monitor`
- `diff_detector`
- `alert_dispatcher`
- `telegram_ui`

## 17. Логика опроса данных

### 17.1. Частоты

- RPC health: каждые 30-60 секунд
- block lag: каждые 30-60 секунд
- validator state: каждые 1-5 минут
- delegations / rewards / withdrawals: каждые 2-10 минут
- upgrade / release checks: каждые 15-60 минут

### 17.2. Антиспам логика

- cooldown per alert type;
- дедупликация идентичных событий;
- уведомление о восстановлении состояния после critical-события;
- группировка мелких stake-изменений в summary.

## 18. Бизнес-логика детекта stake-событий

### 18.1. Для адреса делегатора

На каждой итерации:

- получить список делегаций адреса;
- для каждой делегации получить подробное состояние;
- сравнить с прошлым состоянием;
- проверить withdrawal requests;
- вычислить изменения;
- сгенерировать события.

### 18.2. Для валидатора

На каждой итерации:

- получить состояние валидатора;
- получить aggregate stake;
- при необходимости получить список делегаторов;
- сравнить membership по сетам;
- вычислить приток/отток stake;
- сгенерировать события.

## 19. Приоритеты реализации

### 19.1. MVP

- Добавление `validatorId`, `address`, `RPC URL`
- Подписки на валидатор, делегатора, RPC
- Offline alert
- Lag alert
- Version outdated alert
- Active/inactive validator alert
- Total stake changed alert
- Delegation changed alert
- Undelegate / withdrawal matured alert
- Rewards threshold alert
- Команды `/start`, `/add`, `/list`, `/status`, `/alerts`, `/remove`

### 19.2. Phase 2

- Explorer deep links
- Grouped digest notifications
- Risk scoring валидатора
- Trend-based anomaly detection
- Multi-user watchlists
- Shared public watch pages
- Mini App / dashboard

### 19.3. Phase 3

- Private node agent
- System metrics
- Peer count and systemd monitoring
- Paid tiers / team workspaces
- Web dashboard

## 20. Требования к качеству

- Бот должен устойчиво работать при большом числе подписок.
- Все алерты должны быть идемпотентны.
- Повторная отправка одного и того же события без реального изменения состояния недопустима.
- Все проверки должны быть логируемы.
- Неуспешные RPC-вызовы должны ретраиться с backoff.
- Источники данных должны быть заменяемы через adapter layer.

## 21. Ограничения и продуктовые риски

- Не все данные о ноде доступны из публичного RPC.
- Для части технических метрик нужен приватный агент или exporter.
- Некоторые stake-изменения могут проявляться с epoch delay, и UX должен это объяснять.
- Monad staking precompile имеет особенности: view-like методы вызываются через `CALL`, а не `STATICCALL`.
- Для большого числа отслеживаемых валидаторов список делегаторов может быть дорогим по времени и RPC-нагрузке.

## 22. Объяснение для пользователя внутри продукта

В боте должны быть краткие подсказки:

- изменения по стейкингу могут применяться не мгновенно, а с epoch delay;
- undelegation и withdraw это разные этапы;
- не все технические алерты доступны без публичного RPC;
- для более глубокого мониторинга ноды позже можно будет подключить агент.

## 23. Рекомендуемый стек реализации

Вариант для быстрого MVP:

- Python
- `aiogram`
- `FastAPI`
- `SQLAlchemy`
- `PostgreSQL`
- `APScheduler` или Celery/Redis
- `httpx`

Альтернатива:

- TypeScript
- `grammY` / `telegraf`
- `NestJS`
- `Prisma`
- `PostgreSQL`
- `BullMQ`

## 24. KPI MVP

- Пользователь может добавить объект наблюдения менее чем за 1 минуту.
- Не менее 95% критических алертов доставляются в Telegram менее чем за 60 секунд после детекта.
- False positive rate по critical-алертам не выше согласованного порога.
- Пользователь может различать валидаторские, node и stake-события без обучения.

## 25. Что реализовать первым делом

Первая итерация разработки должна включать:

- сущности БД;
- Telegram flow для добавления объектов;
- адаптер чтения RPC;
- адаптер чтения staking state;
- scheduler;
- diff engine;
- отправку уведомлений;
- базовый UI настройки порогов.

## 26. Ключевое продуктовое решение

Бот не должен опираться на один универсальный "id". Вместо этого продуктовая модель должна быть такой:

- валидатор отслеживается по `validatorId`;
- делегатор отслеживается по `address`;
- нода отслеживается по `RPC URL`;
- один пользователь может связать эти сущности в одну логическую карточку, например:
  - `Label: My Monad Validator`
  - `validatorId: 128`
  - `address: 0xabc...`
  - `rpc_url: https://rpc.example.com`

Это даст корректную поддержку и node-alerts, и stake-alerts, и delegation-alerts.

## 27. Источники

- Monad Staking Overview: https://docs.monad.xyz/reference/staking/overview
- Monad JSON-RPC API Reference: https://docs.monad.xyz/reference/json-rpc/api
- Monad Upgrade Instructions: https://docs.monad.xyz/node-ops/upgrade-instructions
- Monad Changelog: https://docs.monad.xyz/developer-essentials/changelog
- gmonads Public API: https://www.gmonads.com/api
