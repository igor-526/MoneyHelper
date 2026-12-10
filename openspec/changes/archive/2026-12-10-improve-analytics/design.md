## Контекст

Источник задачи: `docs/tasks/055_improve_analytics.md`.

Текущая реализация раздела «Аналитика» ограничена направлением расходов (`type="expense"`), использует одиночный
выбор `wallet_id` / `category_id` только в режиме «Трата», не предоставляет фильтров в режиме «Категории» (и
использует текстовую кнопку «Сначала большие» отдельной строкой), а также не умеет переходить в «Операции» с
автоматическим применением фильтров выбранной категории, кошельков и периода.

Цель проектирования — расширить аналитику на доходы, перевести фильтрацию аналитики на единый мультивыбор на backend
и frontend, сделать панель управления в режиме «Категории» компактной и реализовать быстрый переход в `/transactions`
с инициализацией фильтров из URL, строго соблюдая принципы SOLID и существующие паттерны `AGENTS.md`. Миграция БД не
требуется.

## Архитектурные решения и SOLID

- **SRP (единственная ответственность)**:
  - На backend парсинг списков UUID остаётся в `api.schemas.operation_filter.OperationIds`, валидация query-параметров
    — в `AnalyticsQueryParams`, оркестрация расчёта и курсов — в `AnalyticsService`, SQL-отбор — в
    `TransactionRepository`.
  - На frontend чистая логика изолируется в отдельные модули без зависимости от React/AntD: `analyticsFilters.ts`
    (состояние и подсчёт фильтров аналитики), `analyticsNavigation.ts` (вычисление ID категорий для drill-down и
    сборка URL `/transactions`), `categoryRows.ts` (группировка корней/потомков и сворачивание «Прочие»),
    `dailySpending.ts` (дневная серия для расхода/дохода), `operationFilters.ts` (парсинг фильтров из URL для
    `TransactionsPage`).
- **OCP (открытость/закрытость)**:
  - Направления аналитики («Расход» / «Доход»), подписи режимов и тексты дневного графика/таблицы/пустых состояний
    выносятся в конфигурационные таблицы, а не дублируются копированием компонентов.
- **LSP (подстановка Барбары Лисков)**:
  - `TransactionRepository` (SQLAlchemy Core) и `FakeTransactionRepository` одинаково обрабатывают `wallet_ids` и
    `category_ids`, включая пустой список `[]` и совместное использование с `wallet_id`/`category_id`.
- **ISP / DIP**:
  - `core` не зависит от FastAPI/SQLAlchemy; `AnalyticsService` получает данные через узкий протокол
    `TransactionRepository`.
  - На frontend компоненты режимов получают через пропсы только нужный контекст (`direction`, `range`, `dateRange`,
    `filters`, `onFiltersChange`) и используют общий `AnalyticsFiltersPopup`.

## Проектирование Backend (без миграции БД)

### 1. Схемы и роутер (`backend/src/api/schemas/analytics.py`, `backend/src/api/analytics.py`)

- В `AnalyticsQueryParams` добавить опциональные поля с переиспользованием `OperationIds` из
  `api.schemas.operation_filter`:
  - `wallet_ids: OperationIds | None = None`
  - `category_ids: OperationIds | None = None`
- Существующие одиночные поля `wallet_id: UUID | None = None` и `category_id: UUID | None = None` сохраняются без
  изменений для полной обратной совместимости.
- Поскольку `OperationIds` использует `BeforeValidator(split_ids)`:
  - строка `"<uuid1>,<uuid2>"` разбирается в `[UUID(...), UUID(...)]`;
  - пустая строка `""` разбирается в `[]`;
  - невалидный UUID отклоняется Pydantic с кодом `400` и стандартным JSON `{"detail": [...]}` (через существующий
    обработчик ошибок валидации `api/errors.py`).
- В `get_analytics` (`backend/src/api/analytics.py`) передать `wallet_ids=params.wallet_ids` и
  `category_ids=params.category_ids` в `analytics_service.get_analytics(...)`.

### 2. Сервис (`backend/src/core/services/analytics.py`)

- Расширить сигнатуру `AnalyticsService.get_analytics`:
  - добавить keyword-аргументы `wallet_ids: Sequence[UUID] | None = None` и
    `category_ids: Sequence[UUID] | None = None`.
- Передать `wallet_ids` и `category_ids` в `self._transactions.list_legs_for_analytics(...)`.
- Сохранить неизменным вызов `self._average_rates(...)`: в `list_topup_legs_for_rates` по-прежнему передаётся
  `wallet_id=None`, без `wallet_ids` и `category_ids`, поэтому фильтры кошельков и категорий не влияют на расчёт
  среднего курса воркспейса.
- Когда `wallet_ids == []` или `category_ids == []`, после стандартных проверок диапазона дат, существования
  воркспейса и валидности `display_currency` метод `list_legs_for_analytics` возвращает `[]`, благодаря чему ответ
  составляет `200` с `buckets: []` и `unconverted_currencies: []` без лишнего запроса курсов.

### 3. Протокол, репозиторий и fake-реализация

- `backend/src/core/protocols/repositories/transaction_repository.py`: добавить в `list_legs_for_analytics`
  необязательные keyword-аргументы `wallet_ids: Sequence[UUID] | None = None` и
  `category_ids: Sequence[UUID] | None = None`.
- `backend/src/repositories/transaction.py`: в `list_legs_for_analytics` добавить условия аналогично `_apply_filters`:
  - `if wallet_ids is not None: query = query.where(transactions.c.wallet_id.in_(wallet_ids))`
  - `if category_ids is not None: query = query.where(transactions.c.category_id.in_(category_ids))`
  - Все условия объединяются через SQL `AND`; внутри `.in_(...)` действует `OR`; при передаче пустого списка `[]`
    SQLAlchemy 2.x формирует ложный предикат и возвращает пустой набор строк.
  - Фильтрация по `category_ids` выполняется строго по `transactions.c.category_id IN (...)` без автоматического
    включения дочерних категорий.
  - Существующие условия `transactions.c.linked_expense_id.is_(None)` и `transactions.c.is_rate_only.is_(False)`
    остаются без изменений, обеспечивая учёт только ручных денежных пополнений при `type=CategoryType.INCOME`.
- `backend/tests/fakes/transaction_repository.py`: добавить те же параметры `wallet_ids` и `category_ids` в
  `list_legs_for_analytics`:
  - `if wallet_ids is not None and transaction.wallet_id not in wallet_ids: continue`
  - `if category_ids is not None and transaction.category_id not in category_ids: continue`

## Проектирование Frontend

### 1. Иконки (`frontend/src/shared/ui/icons.ts`)

- Импортировать из `lucide-react` компоненты `ArrowDownWideNarrow` и `ArrowUpNarrowWide`.
- Зарегистрировать их в `UI_ICONS`:
  - `"arrow-down-wide-narrow": ArrowDownWideNarrow` (сортировка «Сначала большие» / `desc`)
  - `"arrow-up-narrow-wide": ArrowUpNarrowWide` (сортировка «Сначала меньшие» / `asc`)
- `BUSINESS_ICONS` и `backend/src/core/icons.json` не затрагиваются, синхронизация в `icons.sync.test.ts` сохраняется.

### 2. Контракт, хук и общее окно фильтров (`features/analytics/`)

- **`Analytics.ts`**:
  - Ввести тип `AnalyticsDirection = "expense" | "income"`.
  - В `AnalyticsFilters` заменить одиночные `walletId`/`categoryId` на списки `walletIds?: string[]` и
    `categoryIds?: string[]` (при необходимости сохранив тип `type?: AnalyticsDirection`).
- **`useAnalytics.ts`**:
  - В `query` передавать:
    - `wallet_ids: filters.walletIds?.join(",")`
    - `category_ids: filters.categoryIds?.join(",")`
  - При `undefined` параметр не отправляется; при `[]` отправляется `""` (backend возвращает пустые `buckets` и
    `unconverted_currencies`).
- **`analyticsFilters.ts`** (заменяет `spendingFilters.ts`):
  - `AnalyticsFilterState`: `{ walletIds?: string[]; categoryIds?: string[] }`.
  - `EMPTY_ANALYTICS_FILTERS: AnalyticsFilterState = {}`.
  - `countAnalyticsFilters(filters)`: возвращает число заданных фильтров (`0..2`), считая `walletIds !== undefined` и
    `categoryIds !== undefined` (включая пустой массив `[]`, т. к. пользователь явно снял все значения).
- **`AnalyticsFiltersPopup.tsx`** (заменяет `SpendingFiltersPopup.tsx`):
  - Обёртка над `FiltersDialog` (нижний `Drawer` на мобильных, `Modal` на широком экране).
  - Пропсы: `open`, `onClose`, `value: AnalyticsFilterState`, `categoryType: AnalyticsDirection`,
    `onApply: (value: AnalyticsFilterState) => void`.
  - Форма черновика создаётся заново при открытии окна и содержит:
    1. `FilterMultiSelect` с `label="Кошелёк"`, опции — `wallets.map((w) => ({ value: w.id, label: w.name }))`.
    2. `FilterMultiSelect` с `label="Категория"`, опции — `categoryOptions(categories)` из `useCategories(categoryType)`
       (древовидные пути `Родитель / Потомок`, только категории нужного типа).
    3. Кнопки «Сбросить» (`onApply(EMPTY_ANALYTICS_FILTERS); onClose()`) и «Применить» (`onApply(draft); onClose()`).
  - Команды «Выбрать всё» и «Инвертировать выбор» идут первыми в каждом `FilterMultiSelect` из коробки.

### 3. Две группы вкладок и изоляция фильтров (`AnalyticsPage.tsx`, `analyticsModes.ts`)

- В `analyticsModes.ts` определить:
  - `ANALYTICS_DIRECTIONS`: `[{ key: "expense", label: "Расход" }, { key: "income", label: "Доход" }]`, по умолчанию
    `"expense"`.
  - Конфигурацию режимов `ANALYTICS_MODES` с подписями по направлению:
    - `key: "categories"`, `labels: { expense: "Категории", income: "Категории" }`, `Panel: CategoriesMode`;
    - `key: "daily"` (или `"spending"`), `labels: { expense: "Трата", income: "Пополнения" }`, `Panel: SpendingMode`.
  - Общий интерфейс пропсов панели `AnalyticsModeProps`:
    - `direction: AnalyticsDirection`
    - `range: AnalyticsRange`
    - `dateRange: DateRange | null`
    - `filters: AnalyticsFilterState`
    - `onFiltersChange: (next: AnalyticsFilterState) => void`
- В `AnalyticsPage.tsx`:
  - Над вкладками режимов отображается верхний `PageTabs` (`ariaLabel="Направление"`): «Расход» / «Доход».
  - Под ним — `PageTabs` (`ariaLabel="Режим"`): «Категории» / «Трата» (для `expense`) или «Категории» / «Пополнения»
    (для `income`).
  - Ниже — общий `DateRangeFilter`, чекбокс «Включать операции „Не участвует в аналитике“» и подпись периода («Весь
    период» / «Выбранный период»).
  - Состояние фильтров хранится раздельно по направлению и режиму:
    `Record<AnalyticsDirection, Record<AnalyticsModeKey, AnalyticsFilterState>>`.
    Это гарантирует полную изоляцию фильтров «Расход» и «Доход» (расходные категории никогда не попадают в доходную
    аналитику и наоборот) и сохраняет фильтры каждого направления при переключении вкладок.

### 4. Режим «Категории» и компактная панель управления (`CategoriesMode.tsx`, `CategoryList.tsx`, `CategoryPie.tsx`, `categoryRows.ts`)

- **`categoryRows.ts`**:
  - Расширить `buildCategoryGroups(buckets, categories, direction: AnalyticsDirection = "expense")`:
    - считывать `amount = direction === "income" ? bucket.income : bucket.expense` и отфильтровывать `Number(amount) > 0`.
  - Расширить `FoldedCategoryRow` (возвращаемый из `foldRows`):
    - для обычного корневого среза `foldedRootIds` отсутствует (используется его `id`);
    - для строки `OTHER_ROW_ID` («Прочие») сохранять `foldedRootIds: rest.map((row) => row.id)`, чтобы при нажатии на
      «Прочие» в легенде диаграммы точно знать все свёрнутые корневые ветви.
- **`CategoriesMode.tsx`**:
  - Запрашивает `useAnalytics({ ...range, groupBy: "category", type: direction, walletIds: filters.walletIds, categoryIds: filters.categoryIds })`
    и `useCategories(direction)`.
  - Компактная панель управления вынесена над условным блоком `groups.length === 0`, чтобы отображаться даже при
    пустом результате (после завершения `isPending`):
    - `<Flex align="center" gap={8}>`:
      1. `<Segmented aria-label="Представление" options={VIEW_OPTIONS} value={view} onChange={setView} block style={{ flex: 1 }} />`
      2. Квадратная кнопка сортировки (`minWidth: 44, minHeight: 44, flex: "none"`):
         - иконка `<Icon name={sortDirection === "desc" ? "arrow-down-wide-narrow" : "arrow-up-narrow-wide"} />`;
         - `aria-label` и `title` равны `SORT_LABELS[sortDirection]` («Сначала большие» / «Сначала меньшие»);
         - `disabled={view === "chart"}` — в представлении «Диаграмма» кнопка остаётся в ряду для стабильной раскладки.
      3. `<Badge count={countAnalyticsFilters(filters)} size="small">` вокруг квадратной кнопки «Фильтры»
         (`aria-label="Фильтры"`, иконка `funnel`, `minWidth: 44, minHeight: 44, flex: "none"`), открывающей
         `AnalyticsFiltersPopup`.
  - Пустое состояние зависит от направления: «Нет расходов за выбранный период» / «Нет пополнений за выбранный период».
  - Передаёт обработчик перехода в `CategoryList` и `CategoryPie`.
- **`CategoryList.tsx`**:
  - Принимает `direction: AnalyticsDirection` (для `aria-label` списка: «Расходы по категориям» / «Пополнения по
    категориям`) и `onSelectCategory: (target: CategoryDrilldownTarget) => void`.
  - Итоговая строка «По всем категориям» остаётся статической (`role="listitem"`, без обработчика нажатия).
  - Каждая строка корневой категории (`{ kind: "root", id: group.id }`) и дочерней категории
    (`{ kind: "descendant", id: row.id }`) рендерится как интерактивный элемент внутри `role="listitem"` (кнопка на
    всю ширину строки с `minHeight: 44`, `cursor: pointer`, сбросом стандартного оформления кнопки и корректным
    фокусом/клавиатурной активацией, без изменения визуального вида и без горизонтальной прокрутки).
- **`CategoryPie.tsx`**:
  - Принимает `direction: AnalyticsDirection` (для `aria-label` диаграммы: «Круговая диаграмма расходов по
    категориям» / «Круговая диаграмма пополнений по категориям`) и
    `onSelectSlice: (target: CategoryDrilldownTarget) => void`.
  - На `<PieChart>`, `<Pie>` и `<Cell>` не навешивается никаких обработчиков навигации — нажатие на саму круговую
    диаграмму ничего не делает.
  - Каждый элемент списка легенды под диаграммой рендерится как интерактивный элемент внутри `role="listitem"`
    (`minHeight: 44`, `cursor: pointer`, клавиатурная доступность):
    - для обычного среза вызывает `onSelectSlice({ kind: "root", id: slice.id })`;
    - для среза `OTHER_ROW_ID` вызывает `onSelectSlice({ kind: "other", rootIds: slice.foldedRootIds ?? [] })`.

### 5. Быстрый переход из аналитики в «Операции» (`analyticsNavigation.ts`)

- Типы цели перехода:
  ```ts
  export type CategoryDrilldownTarget =
    | { kind: "descendant"; id: string }
    | { kind: "root"; id: string }
    | { kind: "other"; rootIds: string[] };
  ```
- Функция `collectBranchCategoryIds(rootIds: string[], categories: Category[]): string[]`:
  - строит карту `childrenByParent: Map<string, string[]>` по `categories`;
  - рекурсивно/итеративно собирает все `rootIds` и всех их потомков с защитой от дублей через `Set`.
- Функция `resolveDrilldownCategoryIds(target, categories, activeCategoryIds)`:
  - для `descendant`: кандидат `[target.id]`;
  - для `root`: кандидаты `collectBranchCategoryIds([target.id], categories)`;
  - для `other`: кандидаты `collectBranchCategoryIds(target.rootIds, categories)`;
  - если `activeCategoryIds !== undefined`, оставляются только ID, входящие в `new Set(activeCategoryIds)`, чтобы
    набор операций на `/transactions` в точности соответствовал сумме нажатой строки.
- Функция `buildTransactionsUrl({ direction, categoryIds, walletIds, dateRange })`:
  - формирует `URLSearchParams`:
    - `tab`: `direction === "income" ? "topup" : "expense"`;
    - `category_ids`: `categoryIds.join(",")`;
    - `wallet_ids`: устанавливается, если `walletIds !== undefined` (`walletIds.join(",")`);
    - `date_from`: `dateRange[0].format("YYYY-MM-DD")`, `date_to`: `dateRange[1].format("YYYY-MM-DD")`, если
      `dateRange !== null`;
  - флаг `includeExcluded` намеренно не включается;
  - возвращает `/transactions?${params.toString()}`.
- В `CategoriesMode` по нажатию вызывается `navigate(buildTransactionsUrl(...))`.

### 6. Дневной режим «Трата» / «Пополнения» (`SpendingMode.tsx`, `dailySpending.ts`, `SpendingChart.tsx`)

- `dailySpending.ts`:
  - `buildDailySpending(buckets, range, direction: AnalyticsDirection = "expense")` и
    `spendingChartSeries(buckets, direction: AnalyticsDirection = "expense")` выбирают поле `bucket.income` при
    `direction === "income"` и `bucket.expense` при `direction === "expense"`.
- `SpendingChart.tsx`:
  - Добавить пропы для подписей (`direction: AnalyticsDirection` или `seriesLabel`/`ariaLabel`):
    - `expense`: тултип «Траты», `aria-label`: `График трат по дням, ${currencyCode}`;
    - `income`: тултип «Пополнения», `aria-label`: `График пополнений по дням, ${currencyCode}`.
- `SpendingMode.tsx`:
  - Работает по конфигурации подписей от `direction` («Траты по дням» / «Пополнения по дням», «Статистика дневных
    трат» / «Статистика дневных пополнений», «Нет расходов за выбранный период» / «Нет пополнений за выбранный
    период»).
  - Использует `filters` и `onFiltersChange` из `AnalyticsModeProps` и общий `AnalyticsFiltersPopup` с
    `categoryType={direction}`.
  - Передаёт `walletIds: filters.walletIds`, `categoryIds: filters.categoryIds`, `type: direction` в `useAnalytics`.
  - Быстрые переходы в `/transactions` не добавляются.

### 7. Инициализация фильтров из URL на странице «Операции» (`operationFilters.ts`, `TransactionsPage.tsx`)

- В `frontend/src/features/transactions/operationFilters.ts`:
  - Добавить константу `URL_FILTER_PARAMS = ["category_ids", "wallet_ids", "date_from", "date_to"] as const`.
  - Реализовать чистую функцию `hasUrlFilterParams(searchParams: URLSearchParams): boolean`.
  - Реализовать чистую функцию `parseOperationFiltersFromUrl(searchParams: URLSearchParams): OperationFiltersState`:
    - `parseIdList(raw: string | null): string[] | undefined` -> `null` возвращает `undefined`, `""` возвращает `[]`,
      непустая строка разбивается по `","` с фильтрацией пустых сегментов;
    - `parseDateRange(fromRaw, toRaw): [Dayjs, Dayjs] | null` -> проверяет формат `/^\d{4}-\d{2}-\d{2}$/` для обеих
      дат, парсит `dayjs(value)`, проверяет валидность календарной даты (обратное форматирование совпадает с исходной
      строкой, чтобы отсечь даты вроде `2026-02-31`) и `!from.isAfter(to)`; иначе возвращает `null`.
- В `frontend/src/features/transactions/TransactionsPage.tsx`:
  - При монтировании инициализировать `filtersByTab` из `searchParams`: если `hasUrlFilterParams(searchParams)`,
    заполнить `filtersByTab[kind.key]` результатом `parseOperationFiltersFromUrl(searchParams)`.
  - Чтобы корректно обрабатывать повторную навигацию на `/transactions?...` (например, возврат/переход по истории
    браузера с новыми параметрами), отслеживать ключ URL-фильтров (`urlFilterKey`) в состоянии без лишних эффектов
    (по тому же React-паттерну сброса состояния при смене ключа, что уже применяется в `OperationsTab.tsx`): когда
    `urlFilterKey` меняется и не пуст, обновлять `filtersByTab[kind.key]` и сбрасывать `pageByTab[kind.key]` на `1`.
  - В `updateFilters(key, next)`:
    - обновлять `filtersByTab` и сбрасывать страницу на `1`;
    - если в `searchParams` присутствуют параметры из `URL_FILTER_PARAMS`, создать копию `searchParams`, удалить из
      неё все `URL_FILTER_PARAMS` и вызвать `setSearchParams(nextParams, { replace: true })` (сохраняя `tab` и
      возможные служебные параметры вроде `expense`).
  - При переключении вкладки в `PageTabs`: `setSearchParams({ [TAB_PARAM]: key }, { replace: true })` по-прежнему
    устанавливает только `tab` и автоматически очищает устаревшие query-параметры фильтров из URL.

## Риски и проверка граничных случаев

1. **Несоответствие суммы корневой категории и списка операций при активном фильтре категорий**: закрывается
   пересечением дерева ветви с активным `categoryIds` в `resolveDrilldownCategoryIds`.
2. **Пустой выбор `[]` в мультиселекте**: проверяется отдельно на backend (`wallet_ids=""` / `category_ids=""` ->
   `200`, `buckets: []`, `unconverted_currencies: []`), в `useAnalytics` (`[]?.join(",") === ""`), в
   `countAnalyticsFilters` (`[] !== undefined` -> учитывается на `Badge`) и в `parseOperationFiltersFromUrl` (`""` ->
   `[]`).
3. **Потеря доступа к кнопке фильтров при пустом результате в «Категории»**: решается вынесением компактной панели
   управления над `EmptyState`.
4. **Клик по круговой диаграмме Recharts**: на `<PieChart>` / `<Pie>` / `<Cell>` отсутствуют обработчики навигации;
   отдельный тест проверяет, что клик по диаграмме не вызывает переход, а клик по пункту легенды (включая «Прочие»)
   вызывает переход с правильным URL.
5. **Переключение между «Расход» и «Доход»**: фильтры хранятся изолированно по направлению, исключая передачу ID
   расходных категорий в `type=income` и наоборот.
6. **Мобильная вёрстка (320–390 px)**: в ряду управления «Категории» `Segmented` занимает `flex: 1`, справа 2
   квадратные кнопки `44 × 44 px` с `gap: 8px`, без переноса и горизонтальной прокрутки; в светлой и тёмной темах
   используются токены Ant Design.
