# Tasks: Тегирование операций

Основание: [docs/tasks/058_tags.md](../../../docs/tasks/058_tags.md).

## 1. Backend: домен, валидация тегов и миграция БД

- [x] 1.1 Создать модуль нормализации и фильтрации тегов (`backend/src/core/schemas/tags.py`: `TAG_MAX_LENGTH = 50`,
  `MAX_TAGS_PER_OPERATION = 20`, `normalize_tags`, неизменяемый `TagFilter` со свойствами `is_active` и
  `is_empty_match`) и добавить поле `tags: tuple[str, ...] = ()` в сущность `Transaction`
  (`backend/src/core/entities/transaction.py`); проверить прохождением unit-тестов (`tests/unit/test_tags.py`:
  нормализация регистра, обрезка пробелов, дедупликация с сохранением порядка, запрет `#`, `,`, пробелов, длины > 50,
  > 20 тегов, все состояния `TagFilter`).
- [x] 1.2 Добавить в таблицу `transactions` (`backend/src/models/transaction.py`) столбец
  `tags` (`ARRAY(Text)`, `NOT NULL`, `DEFAULT '{}'`), ограничение `ck_transactions_rate_only_no_tags`
  (`NOT is_rate_only OR cardinality(tags) = 0`) и GIN-индекс `ix_transactions_tags`; создать и проверить миграцию
  Alembic (`upgrade` и `downgrade`), убедившись в сохранности существующих операций и успешном прогоне `alembic upgrade head`
  / `downgrade -1` / `upgrade head` на тестовой БД.

## 2. Backend: словарь фактических тегов (`GET /api/workspaces/{workspace_id}/tags`)

- [x] 2.1 Определить узкий протокол `TagReader` (`backend/src/core/protocols/repositories/tag_reader.py`), реализовать
  `TagService` (`backend/src/core/services/tag.py`), метод `list_tags` в `TransactionRepository`
  (`backend/src/repositories/transaction.py`, `SELECT DISTINCT unnest(tags)` с фильтрацией по `workspace_id`,
  `is_rate_only IS FALSE` и опциональному `categories.type`) и аналогичный метод в `FakeTransactionRepository`
  (`backend/tests/fakes/transaction_repository.py`); проверить unit-тестами (`tests/unit/test_tag_service.py`).
- [x] 2.2 Добавить схемы (`backend/src/api/schemas/tag.py`: `TagListParams`, `TagsOut`), роутер
  (`backend/src/api/tags.py`: `GET /api/workspaces/{workspace_id}/tags` с `Depends(require_workspace)`), сборку
  зависимостей (`backend/src/depends/tag.py`) и регистрацию роутера в `backend/src/main.py`; проверить API- и
  smoke-тестами (`tests/api/test_tags.py`, `tests/smoke/test_tags.py`: выдача без `type`, с `type=expense` / `type=income`,
  невалидный `type` → `400`, автоисчезновение после удаления последнего использования, изоляция воркспейсов/пользователей
  → `401`/`404`).

## 3. Backend: теги и фильтрация в операциях (`/transactions` и `/topups`)

- [x] 3.1 Расширить схемы `TransactionCreate`/`TransactionOut` и `TopupCreate`/`TopupOut` полем `tags: list[str]`
  (по умолчанию `[]` при создании и `PUT`), добавить `backend/src/api/schemas/tag_filter.py` (`TagList`, `split_tags`),
  расширить `TransactionListParams` и `TopupListParams` параметрами `tags` и `untagged`, пробросить их в
  `backend/src/api/transactions.py` и `backend/src/api/topups.py`; проверить контракты API-тестами.
- [x] 3.2 Обновить `TransactionService` (`create_transaction`, `update_transaction`, `_sync_topup` — атомарная
  синхронизация тегов расхода в связанное автопополнение, `PUT` без `tags` → `[]`) и `TopupService` (`create_topup`,
  `update_topup` с сохранением защиты `409` для автопополнения), а также протоколы и реализации `TransactionRepository`
  (`add`, `update`, `_map_row`, `_apply_tag_filter`), `WalletRepository` и `WorkspaceRepository` (очистка `tags=[]`
  при переводе пополнения в `is_rate_only=True`) и `FakeTransactionRepository`; проверить прохождение существующих и
  новых unit-тестов сервисов.
- [x] 3.3 Добавить unit-, api-, smoke- и infrastructure-тесты (`tests/unit/test_transaction_service.py`,
  `tests/unit/test_topup_service.py`, `tests/api/test_transactions.py`, `tests/api/test_topups.py`,
  `tests/infrastructure/test_transaction_repository.py`): создание/редактирование/очистка тегов, нормализация и `400`
  на невалидные теги, синхронизация в связанное автопополнение, очистка `tags` при переводе в `is_rate_only`, все 5
  состояний фильтра `TagFilter` (не задан, `tags` ИЛИ, `untagged=true`, `tags` + `untagged=true`, пустой выбор
  `tags=""`), сочетание И с другими фильтрами и пагинацией; проверить выполнение `make test-infra`.
- [x] 3.4 Реализовать массовое добавление тегов (`OperationBatchTags` в `backend/src/api/schemas/operation_batch.py`,
  `POST /bulk/tags` в `backend/src/api/transactions.py` и `backend/src/api/topups.py`, метод `OperationBatch.add_tags`
  с объединением без дублей и атомарной проверкой лимита 20 тегов, метод `set_operations_tags` в протоколе,
  `TransactionRepository` и `FakeTransactionRepository` с синхронизацией связанных автопополнений); проверить unit-,
  api-, smoke- и infrastructure-тестами (`tests/unit/test_operation_batch.py`, `tests/api/test_transactions.py`,
  `tests/api/test_topups.py`, `tests/infrastructure/test_transaction_repository.py`: объединение, дедупликация,
  синхронизация автопополнения, `400` при > 20 тегах, `409` для автопополнения в `/topups/bulk/tags`, `404` при
  изоляции).

## 4. Backend: фильтрация по тегам в аналитике (`/analytics`) и истории курса (`/analytics/rates`)

- [x] 4.1 Расширить `AnalyticsQueryParams`, `backend/src/api/analytics.py`, `AnalyticsService.get_analytics`, протокол
  и реализации `TransactionRepository.list_legs_for_analytics` (`repositories/transaction.py` и
  `FakeTransactionRepository`) поддержкой `TagFilter` (фильтрация только операций отчёта без влияния на `_average_rates`
  и период использования; пустой выбор `tags=""` → `200` с `buckets: []`, `unconverted_currencies: []`); проверить
  unit-, api- и infrastructure-тестами (`tests/unit/test_analytics_service.py`, `tests/api/test_analytics.py`,
  `tests/infrastructure/test_transaction_repository.py`).
- [x] 4.2 Расширить `ExchangeRateHistoryQueryParams`, `backend/src/api/analytics.py`,
  `ExchangeRateHistoryService.get_history`, протокол и реализации `TransactionRepository.list_dated_topup_legs` (включая
  `_prior_topups` для `baseline`: при активном `TagFilter` отбирать только локальные пополнения текущего воркспейса с
  `is_rate_only IS FALSE`, при неактивном — сохранять полную общую историю общих кошельков) и
  `FakeTransactionRepository`; проверить unit-, api-, smoke- и infrastructure-тестами
  (`tests/unit/test_exchange_rate_history_service.py`, `tests/api/test_exchange_rate_history.py`,
  `tests/infrastructure/test_transaction_repository.py`), включая изоляцию общих кошельков и совместимость с
  `fixed_rates`.

## 5. Frontend: API тегов, модель фильтра, ввод и отображение тегов операций

- [x] 5.1 Добавить `tags: string[]` в типы операций, создать `frontend/src/features/transactions/useTags.ts`
  (`tagsQueryKey`, `useTags(type?)`) и обновить `invalidateOperationCaches` для инвалидации `["tags", workspaceId]`;
  создать чистый модуль `frontend/src/features/transactions/tagFilter.ts` (`UNTAGGED_OPTION_VALUE = "#untagged"`,
  `TagFilterValue`, `toTagSelectValue`, `fromTagSelectValue`, `hasActiveTagFilter`, `toTagQueryParams`,
  `parseTagFilterFromUrl`); проверить unit-тестами (`useTags.test.ts`, `tagFilter.test.ts`).
- [x] 5.2 Создать компонент `frontend/src/features/transactions/TagInput.tsx` (чипы без `#` на токенах темы antd,
  разделение по пробелу и Enter, автоподсказки с подстрочным поиском без учёта регистра, чистая валидация
  `validateTags` на запрет `#`/`,`/пробелов, длину ≤ 50 и количество ≤ 20) и подключить его в `TransactionForm.tsx` и
  `TopupForm.tsx` (общие подсказки `useTags()`, `KNOWN_FIELDS`, серверные ошибки `400`, очистка поля при флажке
  «Добавить ещё»); проверить тестами (`TagInput.test.tsx`, `TransactionForm.test.tsx`, `TopupForm.test.tsx`).
- [x] 5.3 Обновить `frontend/src/features/transactions/TransactionCard.tsx` для компактного отображения чипов тегов без
  `#` с переносом по строкам и цветами из токенов темы (без вывода блока при `tags: []` и без перехвата
  клика/выделения карточки); проверить тестами (`TransactionCard.test.tsx`).
- [x] 5.4 Добавить иконку `tag` (`Tag`) в `UI_ICONS` файла `frontend/src/shared/ui/icons.ts` (вне `BUSINESS_ICONS`,
  проверить `icons.sync.test.ts`), расширить `useOperationBatch.ts` действием `"tags"` (`POST .../bulk/tags`) и
  добавить в `OperationsTab.tsx` кнопку-иконку и модальное окно «Добавить теги» с `TagInput`, общими подсказками
  `useTags()` и валидацией `validateTags`; проверить тестами (`TransactionsPage.test.tsx`: массовое добавление тегов
  на вкладках «Расход» и «Пополнение», подсказки, блокировка при пустом/невалидном вводе, сброс выбора и обновление
  списка и словаря тегов).

## 6. Frontend: фильтрация по тегам в операциях, аналитике и на вкладке «Курс»

- [x] 6.1 Обновить `operationFilters.ts`, `OperationFiltersPopup.tsx`, `useTransactions.ts`, `useTopups.ts` и
  `TransactionsPage.tsx`: добавить мультиселект «Теги» (`useTags(categoryType)` + «Без тега» последним элементом,
  команды «Выбрать всё» и «Инвертировать выбор»), передачу `tags` и `untagged` в запросы, учёт в счётчике `Badge`,
  сброс страницы на первую, независимое состояние по вкладкам, инициализацию и очистку `tags`/`untagged` в URL
  (`replace: true`); проверить тестами (`operationFilters.test.ts`, `OperationFiltersPopup.test.tsx`,
  `TransactionsPage.test.tsx`).
- [x] 6.2 Обновить `analyticsFilters.ts`, `AnalyticsFiltersPopup.tsx`, `analyticsNavigation.ts`, `useAnalytics.ts`,
  `CategoriesMode.tsx` и `SpendingMode.tsx`: добавить мультиселект «Теги» (типизированный `useTags("expense")` /
  `useTags("income")` + «Без тега» последним пунктом), изолированное состояние по направлениям и режимам, передачу
  `tags` и `untagged` в `GET /analytics` и при быстром переходе из «Категории» в `/transactions`; проверить тестами
  (`analyticsFilters.test.ts`, `analyticsNavigation.test.ts`, `useAnalytics.test.ts`, `AnalyticsPage.test.tsx`).
- [x] 6.3 Обновить `useExchangeRateHistory.ts` и `RateHistoryTab.tsx`: добавить мультиселект «Теги» под селектором
  «Кошелёк» (`useTags("income")` + «Без тега», команды «Выбрать всё» / «Инвертировать выбор», немедленное применение,
  сброс при смене воркспейса) и передачу `tags`/`untagged` в `GET /analytics/rates`; проверить тестами
  (`useExchangeRateHistory.test.ts`, `RateHistoryTab.test.tsx`).

## 7. Журнал изменений

- [x] 7.1 Добавить краткое пользовательское описание тегирования расходов и пополнений (включая массовое добавление
  тегов к выбранным операциям) и фильтрации по тегам в операциях, аналитике и истории курса в раздел «Не выпущено»
  файла `CHANGELOG.md` и проверить читаемость записи по правилам `AGENTS.md`.

## 8. QualityGate (независимый субагент)

- [x] 8.1 Провести ревью diff на соответствие `docs/tasks/058_tags.md`, артефактам OpenSpec и правилам SOLID, затем
  выполнить `make format`, `make lint`, `make test` и `make test-infra` и убедиться в полном прохождении всех проверок
  без ошибок.
- [x] 8.2 Пересобрать Docker-образы командами `make be-build` и `make fe-docker-build`, применить новую миграцию
  Alembic к действующей БД до запуска нового backend (`make be-migrate`), обновить контейнеры командами `make be` и
  `make fe-docker`, проверить ревизию Alembic, состояние контейнеров и доступность backend и frontend по HTTP
  (сохраняя контейнер PostgreSQL и его том).
- [x] 8.3 Проверить затронутые сценарии smoke-тестами API (`GET /tags` без `type` и с `type=expense`/`income`,
  `POST/PUT/GET` расходов и пополнений с `tags`, `POST /transactions/bulk/tags` и `POST /topups/bulk/tags`,
  синхронизацию автопополнения, автоматическое исчезновение тега после удаления последнего использования, фильтрацию `/transactions`, `/topups`, `/analytics` и `/analytics/rates` по
  `tags`, `untagged` и пустому выбору, изоляцию воркспейсов) и пройти пользовательские сценарии в браузере на мобильном
  (320–390 px, без горизонтальной прокрутки) и широком экранах в светлой и тёмной темах: ввод тегов через пробел с
  чипами и общими подсказками, валидацию запрещённого `#`, вывод в списке операций, редактирование и исчезновение
  удалённого тега, массовое добавление тегов к нескольким выбранным операциям с подсказками, фильтрацию по тегам и
  «Без тега» в операциях, аналитике (включая быстрый переход из «Категории» в
  `/transactions`) и на вкладке «Курс».

## Workflow follow-up

- Оставить изменение `add-operation-tags` открытым до пользовательской проверки.
- Архивировать изменение только по явной команде пользователя после проверки.
