# Design: Тегирование операций

Основание: [docs/tasks/058_tags.md](../../../docs/tasks/058_tags.md).

## Context

Операции расходов и пополнений хранятся в единой таблице `transactions` (`backend/src/models/transaction.py`) и
представлены доменной сущностью `Transaction` (`backend/src/core/entities/transaction.py`). Тип операции
(`expense`/`income`) определяется через `categories.type`. У таблицы есть два важных инварианта, влияющих на
проектирование тегов:
1. Связанные автопополнения (`linked_expense_id IS NOT NULL`) создаются и обновляются атомарно из
   `TransactionService._sync_topup`, отображаются в `/topups` и участвуют в расчёте курса, но исключены из денежных
   доходов в `GET /analytics` (`linked_expense_id IS NULL`).
2. Технические записи курса (`is_rate_only = True`, `workspace_id IS NULL`, `category_id IS NULL`,
   `linked_expense_id IS NULL`) создаются в `WalletRepository` и `WorkspaceRepository` при отключении общего кошелька
   или удалении воркспейса. Кроме того, `shared_topup_ids(workspace_id)` в `TransactionRepository` подтягивает для
   расчёта курса пополнения общих кошельков из других подключённых воркспейсов в пределах периода использования
   текущего воркспейса.

На frontend уже существует переиспользуемый компонент `FilterMultiSelect` (`shared/ui/FilterMultiSelect.tsx`) с
командами «Выбрать всё» и «Инвертировать выбор», а также окна фильтров `OperationFiltersPopup` и
`AnalyticsFiltersPopup`, URL-синхронизация фильтров для быстрого перехода из аналитики в операции и вкладка
`RateHistoryTab` для истории курса.

## Goals / Non-Goals

**Goals:**
- Хранить теги непосредственно в `transactions` без отдельной таблицы тегов и без экрана настроек тегов.
- Гарантировать мгновенное исчезновение тега из словаря (подсказок и фильтров) после удаления его последнего
  использования в воркспейсе.
- Обеспечить единую и непротиворечивую фильтрацию по `tags` и `untagged` во всех списках операций, во всех режимах
  аналитики и в истории курса.
- Строго соблюсти изоляцию данных и тегов между воркспейсами и пользователями, включая общие кошельки и `is_rate_only`.
- Сохранить чистую слоистую архитектуру (SOLID, разделение протоколов, отсутствие SQL вне `repositories/`).

**Non-Goals:**
- Справочник тегов, метаданные тегов (цвета, иконки, описания), переименование или объединение тегов.
- Массовое удаление или полная замена тегов через `bulk/*` (реализуется только массовое добавление тегов).
- Теги в `fixed_rates`, AI-импорте (`batch-create`/`expense-preview`), калькуляторе `GET /exchange-rates` и
  карточке `GET /wallets/{id}/rates`.
- Группировка аналитики `group_by=tag` и фильтрация по логическому И между тегами.

## Decisions

### 1. Схема БД и миграция Alembic

В таблицу `transactions` (`backend/src/models/transaction.py`) добавляется:
- столбец `tags`: `Column("tags", ARRAY(Text), nullable=False, server_default=text("'{}'::text[]"))`;
- ограничение `CheckConstraint("NOT is_rate_only OR cardinality(tags) = 0", name="ck_transactions_rate_only_no_tags")`;
- GIN-индекс `Index("ix_transactions_tags", transactions.c.tags, postgresql_using="gin")`.

**Почему `TEXT[]` в `transactions`, а не отдельная таблица или `JSONB`:**
- Прямо выполняет требование задачи «без отдельной таблицы» и гарантирует отсутствие «осиротевших» тегов.
- Нативный PostgreSQL `TEXT[]` с GIN-индексом эффективно поддерживает оператор пересечения `&&` (`overlap`, для ИЛИ
  по списку тегов) и простое условие `cardinality(tags) = 0` (для `untagged=true`), а `SELECT DISTINCT unnest(tags)`
  тривиально извлекает актуальный словарь воркспейса.
- Миграция Alembic (`upgrade`):
  1. `op.add_column("transactions", sa.Column("tags", postgresql.ARRAY(sa.Text()), nullable=False, server_default=sa.text("'{}'::text[]")))`
  2. `op.create_check_constraint("ck_transactions_rate_only_no_tags", "transactions", "NOT is_rate_only OR cardinality(tags) = 0")`
  3. `op.create_index("ix_transactions_tags", "transactions", ["tags"], postgresql_using="gin")`
- Обратная миграция (`downgrade`): удаляет индекс, check constraint и столбец `tags`.
- Существующие строки в production-БД автоматически получают `'{}'` без переписывания данных и без нарушения
  `ck_transactions_rate_only_no_tags`.

В `WalletRepository` и `WorkspaceRepository` при переводе пополнений в `is_rate_only=True` в `.values(...)` явно
добавляется `tags=[]`, чтобы удовлетворить `ck_transactions_rate_only_no_tags` и не сохранять локальные теги в
отвязанных записях курса.

### 2. Нормализация, ограничения и структура `TagFilter`

Единые правила валидации и нормализации выносятся в чистый модуль домена `core/schemas/tags.py` (без зависимостей от
FastAPI/SQLAlchemy):
- `TAG_MAX_LENGTH = 50`, `MAX_TAGS_PER_OPERATION = 20`.
- `normalize_tags(raw: Sequence[str]) -> tuple[str, ...]`:
  - для каждого элемента: `strip().lower()`;
  - отклонение (`ValueError` → HTTP 400): пустая строка, длина > 50, наличие `#`, `,` или любого пробельного символа
    (`\s`);
  - дедупликация с сохранением порядка первого появления;
  - отклонение, если итоговое количество > 20.
- Для query-параметров в `api/schemas/tag_filter.py`:
  - `TagList = Annotated[list[str], BeforeValidator(split_tags)]`: аналогично `OperationIds`, строка `""` разбирается
    в `[]`, `"a,b"` — в `["a", "b"]`, каждый элемент валидируется теми же правилами (`normalize_tag`, без ограничения
    на 20 в фильтре или с разумным лимитом, например до 100 тегов в запросе, дедупликация).
  - Параметры `tags: TagList | None = None` и `untagged: bool = False` добавляются в `TransactionListParams`,
    `TopupListParams`, `AnalyticsQueryParams` и `ExchangeRateHistoryQueryParams`.
- В домене (`core/entities/tag_filter.py` или `core/schemas/tags.py`) вводится неизменяемый value object
  `TagFilter(tags: tuple[str, ...] | None = None, untagged: bool = False)` со свойствами:
  - `is_active`: `self.tags is not None or self.untagged`;
  - `is_empty_match`: `self.tags == () and not self.untagged`.

**Почему два query-параметра (`tags` + `untagged`), а не магическое значение в `tags`:**
- Нет конфликтов с пользовательскими словами, валидация `tags` остаётся однородной, схема OpenAPI прозрачна.
- Покрываются все 5 состояний фильтра: не задан, только теги (ИЛИ), только «Без тега», теги ИЛИ «Без тега», пустой
  выбор (`tags=""` без `untagged=true`).

### 3. Архитектура backend по SOLID

- **Сущность**: `Transaction` (`core/entities/transaction.py`) получает поле `tags: tuple[str, ...] = ()`.
- **Узкий протокол словаря (ISP)**: `core/protocols/repositories/tag_reader.py` определяет `TagReader` с единственным
  методом `list_tags(workspace_id: UUID, *, type: CategoryType | None = None) -> list[str]`. `TransactionRepository`
  реализует `TagReader` (SQL `SELECT DISTINCT unnest(transactions.tags) AS tag FROM transactions JOIN categories ...
  WHERE transactions.workspace_id = :workspace_id AND transactions.is_rate_only IS FALSE [AND categories.type = :type]
  ORDER BY tag ASC`).
- **Сервис словаря (SRP)**: `core/services/tag.py` — `TagService(tags: TagReader)` с методом
  `list_tags(workspace_id: UUID, *, type: CategoryType | None = None) -> list[str]`.
- **HTTP и DI**:
  - `api/schemas/tag.py` (`TagListParams`, `TagsOut(items: list[str])`),
  - `api/tags.py` (`GET /api/workspaces/{workspace_id}/tags`, защита `Depends(require_workspace)` → 401/404),
  - `depends/tag.py` (`get_tag_service`), регистрация роутера в `main.py`.
- **Операции**:
  - `TransactionCreate` / `TopupCreate` (и их алиасы `TransactionUpdate` / `TopupUpdate`) получают
    `tags: list[str] = Field(default_factory=list)` с валидатором нормализации; `TransactionOut` / `TopupOut` —
    `tags: list[str]`.
  - `TransactionService.create_transaction` / `update_transaction` сохраняют `tags` и передают `expense.tags` в
    `_sync_topup`, синхронизируя их в связанное автопополнение (`linked_expense_id`).
  - `TopupService.create_topup` / `update_topup` сохраняют `tags` (защита `linked_expense_id is not None` → 409
    сохраняется без изменений).
- **Массовое добавление тегов (`OperationBatch`)**:
  - `api/schemas/operation_batch.py`: добавляется `OperationBatchTags(OperationBatchDelete)` с полем
    `tags: list[str] = Field(min_length=1, max_length=20)` и валидатором `normalize_tags`.
  - В `api/transactions.py` и `api/topups.py` добавляются эндпоинты `POST /bulk/tags` (`204 No Content`),
    вызывающие `service.batch.add_tags(workspace_id, body.ids, body.tags)`.
  - `OperationBatch.add_tags(workspace_id, ids, tags)` использует общий `_validate(workspace_id, ids)` (блокировка
    дерева категорий и выбранных операций в отсортированном порядке, проверка принадлежности воркспейсу и типу →
    `404`, проверка `linked_expense_id is not None` → `409`), затем в домене для каждой операции вычисляет
    объединённый список `normalize_tags([*operation.tags, *normalized_tags])` (сохранение порядка, дедупликация,
    единая проверка лимита `MAX_TAGS_PER_OPERATION = 20`: при `ValueError` у любой операции поднимается
    `ClientError` → `400` до записи в БД, сохраняя всю группу без изменений). Затем передаёт изменённые пары
    `{operation_id: merged_tags}` в `TransactionRepository.set_operations_tags(workspace_id, updates, now,
    sync_linked_topups=(self._kind is CategoryType.EXPENSE))`.
  - `TransactionRepository.set_operations_tags` и `FakeTransactionRepository.set_operations_tags` обновляют
    `tags` и `updated_at` для каждого `operation_id` и при `sync_linked_topups=True` синхронизируют те же итоговые
    `tags` в связанное автопополнение (`linked_expense_id == operation_id`), гарантируя полную эквивалентность (LSP).
  - `TransactionRepository` обновляет `add`, `update`, `_map_row` и добавляет единый хелпер `_apply_tag_filter(query, tag_filter)`:
    - если `not tag_filter.is_active`: запрос не меняется;
    - если `tag_filter.is_empty_match`: `query.where(false())`;
    - иначе строит `conditions = []`: при непустом `tag_filter.tags` добавляет
      `transactions.c.tags.overlap(list(tag_filter.tags))`, при `tag_filter.untagged` добавляет
      `func.cardinality(transactions.c.tags) == 0`, затем `query.where(or_(*conditions))`.

### 4. Аналитика и история курса (`AnalyticsService` и `ExchangeRateHistoryService`)

- **`AnalyticsService.get_analytics`**:
  - Принимает `tag_filter: TagFilter | None = None` и передаёт его только в `list_legs_for_analytics`.
  - `_average_rates` по-прежнему вызывает `list_topup_legs_for_rates` **без** `tag_filter`, поэтому фильтрация
    расходов по расходным тегам не ломает конвертацию валют.
- **`ExchangeRateHistoryService.get_history`**:
  - Принимает `tag_filter: TagFilter | None = None` и передаёт его в `list_dated_topup_legs`.
  - Валидация `base_currency_id`, `quote_currency_id`, `wallet_id` и чтение `fixed_rates` выполняются по всему
    воркспейсу как раньше (если после фильтрации по тегам не остаётся пополнений — ответ `200` с `points: []`,
    `wallet_points: {}`).
  - В `TransactionRepository.list_dated_topup_legs` (и в `_prior_topups` для `baseline` кросс-курсов):
    - когда `tag_filter` не активен — поведение идентично текущему (используется `shared_topup_ids(workspace_id)` со
      всеми общими пополнениями и `is_rate_only`);
    - когда `tag_filter` активен — дополнительно применяются условия
      `transactions.c.workspace_id == workspace_id`, `transactions.c.is_rate_only.is_(False)` и
      `_apply_tag_filter(query, tag_filter)` как к основному запросу, так и к `_prior_topups`.
  - Таким образом:
    1) сохраняется ограничение периодом использования воркспейса (через `shared_topup_ids`);
    2) пополнения чужих воркспейсов и `is_rate_only` не участвуют при фильтрации по тегам и не раскрывают чужие теги;
    3) приведённые курсы (`fixed_rates`) корректно строятся на основе отфильтрованных по тегам пополнений и их
       подходящего `baseline`.

### 5. Архитектура frontend по SOLID

- **API и кэш**:
  - `features/transactions/useTags.ts`: `tagsQueryKey(workspaceId, type?)` и хук `useTags(type?: CategoryType)` →
    `GET /api/workspaces/{workspaceId}/tags` (с `query: { type }` при наличии `type`).
  - `invalidateOperationCaches` дополнительно инвалидирует `["tags", workspaceId]` (префиксный ключ сбрасывает сразу
    и общие подсказки, и типизированные списки `expense`/`income`).
- **Модель тегового фильтра (`features/transactions/tagFilter.ts`)**:
  - Чистый модуль (без JSX) с константой `UNTAGGED_OPTION_VALUE = "#untagged"` (гарантированно не конфликтует с
    пользовательскими тегами, т.к. `#` запрещён) и типом `TagFilterValue = { tags?: string[]; untagged?: boolean }`.
  - Чистые функции преобразования:
    - `toTagSelectValue(filter, availableTags) -> string[] | undefined` (для `FilterMultiSelect`);
    - `fromTagSelectValue(selected, availableTags) -> TagFilterValue` (если выбраны все доступные теги + «Без тега»
      или сняты все, преобразует корректно в `{ tags: ..., untagged: ... }`, в частности при снятии всех — `{ tags: [],
      untagged: false }`);
    - `hasActiveTagFilter(filter) -> boolean` (для счётчика `Badge`);
    - `toTagQueryParams(filter) -> { tags?: string; untagged?: boolean }` (для API и URL);
    - `parseTagFilterFromUrl(searchParams) -> TagFilterValue`.
  - При смене списка доступных тегов (например, тег исчез после удаления операции) `fromTagSelectValue` и
    `toTagSelectValue` не падают: опции всегда содержат актуальные теги + последним элементом `{ value: "#untagged",
    label: "Без тега" }`.
- **Поле ввода тегов (`features/transactions/TagInput.tsx`)**:
  - Презентационный компонент на базе `antd` `Select` (`mode="tags"`, `tokenSeparators={[" "]}`, `allowClear`,
    `showSearch`) с кастомным `tagRender` на `antd` `Tag` (цвета только из `theme.useToken()`, `closable`, без `#`,
    адаптивный перенос чипов).
  - Получает `suggestions: readonly string[]` извне (`useTags()` вызывается в `TransactionForm` и `TopupForm`),
    нормализует ввод (`split(/\s+/)`, `trim().toLowerCase()`, дедупликация) и отдаёт массив строк в `Form.Item`.
  - Чистая функция валидации `validateTags(value)` проверяет запрет `#`, `,`, пробелов, длину ≤ 50 и количество ≤ 20;
    добавляется в `rules` поля `tags` форм `TransactionForm` и `TopupForm`, а `"tags"` добавляется в `KNOWN_FIELDS`.
- **Отображение в списке (`TransactionCard.tsx`)**:
  - Компактный `<Flex wrap gap={4}>` с `antd` `Tag` (без `#`, с `style` на токенах темы) при `transaction.tags?.length`.
  - Клик по чипам не перехватывает клик/удержание карточки.
- **Массовое добавление тегов (`OperationsTab.tsx`, `useOperationBatch.ts`, `shared/ui/icons.ts`)**:
  - В `UI_ICONS` (`shared/ui/icons.ts`, вне `BUSINESS_ICONS`) добавляется иконка `tag` (`Tag` из `lucide-react`).
  - `useOperationBatch` переводится на дискриминированное объединение `BatchAction` (`"delete"` | `"move"` |
    `"tags"`), отправляя для `"tags"` `POST /api/workspaces/{workspaceId}/{resource}/bulk/tags` с `{ ids, tags }` и
    инвалидируя кэши операций, аналитики, курсов и `["tags", workspaceId]`.
  - В панели `selectionMode` компонента `OperationsTab` рядом с кнопками «Перенести» (`folder-input`) и «Удалить»
    (`trash-2`) добавляется кнопка-иконка «Добавить теги» (`aria-label="Добавить теги"`, `icon="tag"`).
  - При нажатии открывается `Modal` «Добавить теги» с тем же презентационным `TagInput` и общими подсказками
    `useTags()` (все теги расходов и пополнений текущего воркспейса) и валидацией `validateTags`. Кнопка «Добавить»
    заблокирована при пустом вводе, ошибке валидации или отправке; при успехе модалка закрывается, выбор
    сбрасывается и страница переходит на первую (как у «Перенести» и «Удалить»).
- **Фильтры в трёх местах**:
  - `OperationFiltersPopup`: `FilterMultiSelect` «Теги» с опциями `useTags(categoryType)` + «Без тега».
  - `AnalyticsFiltersPopup`: `FilterMultiSelect` «Теги» с опциями `useTags(categoryType)` + «Без тега».
  - `RateHistoryTab`: `FilterMultiSelect` «Теги» под селектором «Кошелёк» с опциями `useTags("income")` + «Без тега»
    (локальное состояние внутри `WorkspaceRateHistoryTab`, автоматически сбрасывается при смене `workspaceId` через
    `key={workspaceId}`).
  - `analyticsNavigation.ts` (`buildTransactionsUrl`) и `operationFilters.ts` (`URL_FILTER_PARAMS`,
    `parseOperationFiltersFromUrl`, `countActiveFilters`) расширяются параметрами `tags` и `untagged`.

## Risks / Trade-offs

- **Удаление последнего тега при уже открытом фильтре**: если пользователь отфильтровал список по тегу `x`, затем
  отредактировал единственную операцию и снял `x`, кэш тегов обновится, а активный фильтр `tags=x` честно покажет
  пустой список; в окне «Фильтры» кнопка «Сбросить» или снятие значения вернёт обычный список. Чтобы выбранный, но
  уже исчезнувший тег не выглядел «сломанным» в `FilterMultiSelect`, при рендере опций можно не падать и позволять
  снять его либо сбросить фильтр.
- **Сортировка словаря тегов**: `ORDER BY tag ASC` в PostgreSQL зависит от локали БД, а в `InMemoryTransactionRepository`
  — от лексикографической сортировки Python; в unit- и инфраструктурных тестах достаточно проверять точный набор и
  детерминированный возрастающий порядок.
- **Отсутствие режима И между тегами**: осознанный компромисс для единообразия с `wallet_ids`/`category_ids` и
  простоты мобильного UI; при необходимости в будущем может быть добавлен отдельный параметр `tags_mode=all|any` без
  ломки контракта.
- **Производительность `SELECT DISTINCT unnest(tags)`**: при типичных объёмах личного учёта (тысячи операций в
  воркспейсе) сканирование по `workspace_id` занимает единицы миллисекунд и не требует денормализованной таблицы.
