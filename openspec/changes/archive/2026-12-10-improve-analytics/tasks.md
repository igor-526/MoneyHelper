## 1. Backend: мультивыбор `wallet_ids` и `category_ids` в аналитике

- [x] 1.1 Расширить `AnalyticsQueryParams` в `backend/src/api/schemas/analytics.py` опциональными параметрами
  `wallet_ids: OperationIds | None = None` и `category_ids: OperationIds | None = None` (с переиспользованием
  `api.schemas.operation_filter.OperationIds` и сохранением одиночных `wallet_id` и `category_id`) и пробросить их в
  `backend/src/api/analytics.py`.
- [x] 1.2 Расширить `AnalyticsService.get_analytics` (`backend/src/core/services/analytics.py`) и протокол
  `TransactionRepository.list_legs_for_analytics`
  (`backend/src/core/protocols/repositories/transaction_repository.py`) параметрами `wallet_ids` и `category_ids`,
  убедившись, что `_average_rates` не ограничивается этими фильтрами.
- [x] 1.3 Обновить `TransactionRepository.list_legs_for_analytics` (`backend/src/repositories/transaction.py`) и
  `FakeTransactionRepository.list_legs_for_analytics` (`backend/tests/fakes/transaction_repository.py`) для фильтрации
  по `wallet_ids` и `category_ids` (ИЛИ внутри списка, И между фильтрами, пустой список `[]` -> пустая выборка,
  точные ID категорий без потомков, сохранение `linked_expense_id IS NULL` и `is_rate_only IS FALSE`).
- [x] 1.4 Добавить unit-, api-, smoke- и infrastructure-тесты backend (`tests/unit/test_analytics_service.py`,
  `tests/api/test_analytics.py`, `tests/smoke/test_category_analytics.py`,
  `tests/infrastructure/test_transaction_repository.py`): мультивыбор `wallet_ids`/`category_ids`, пустые строки
  `wallet_ids=""`/`category_ids=""` -> 200 с пустыми `buckets` и `unconverted_currencies`, невалидный UUID -> 400,
  обратная совместимость `wallet_id`/`category_id`, отсутствие влияния фильтров на средний курс, учёт только ручных
  пополнений при `type=income`.

## 2. Frontend: иконки, типы, фильтры и две группы вкладок аналитики

- [x] 2.1 Добавить иконки `arrow-down-wide-narrow` (`ArrowDownWideNarrow`) и `arrow-up-narrow-wide`
  (`ArrowUpNarrowWide`) в `UI_ICONS` файла `frontend/src/shared/ui/icons.ts` (не затрагивая `BUSINESS_ICONS`),
  проверить прохождение `icons.sync.test.ts`.
- [x] 2.2 Обновить `frontend/src/features/analytics/Analytics.ts` и `useAnalytics.ts`: ввести тип
  `AnalyticsDirection = "expense" | "income"`, перейти на `walletIds`/`categoryIds` с сериализацией через запятую
  (`wallet_ids`/`category_ids`, пустой массив `[]` -> `""`), обновить `useAnalytics.test.ts`.
- [x] 2.3 Создать `analyticsFilters.ts` (состояние `AnalyticsFilterState`, `EMPTY_ANALYTICS_FILTERS`,
  `countAnalyticsFilters`) и общий `AnalyticsFiltersPopup.tsx` на базе `FiltersDialog` и `FilterMultiSelect`
  («Кошелёк» и «Категория» через `categoryOptions(categories)` для `expense`/`income`, с командами «Выбрать всё» и
  «Инвертировать выбор», кнопками «Сбросить» и «Применить»); удалить устаревшие `spendingFilters.ts` и
  `SpendingFiltersPopup.tsx`, перенести и дополнить тесты в `analyticsFilters.test.ts`.
- [x] 2.4 Обновить `analyticsModes.ts` и `AnalyticsPage.tsx`: добавить верхнюю группу вкладок `PageTabs` («Расход» по
  умолчанию / «Доход»), нижнюю группу `PageTabs` («Категории» / «Трата» для «Расход» и «Категории» / «Пополнения»
  для «Доход») и изолированное хранение состояния фильтров по кошелькам и категориям между «Расход» и «Доход».

## 3. Frontend: режим «Категории», режим «Пополнения» и быстрый переход в «Операции»

- [x] 3.1 Обновить `categoryRows.ts` (`buildCategoryGroups` с поддержкой `direction: "expense" | "income"` и
  сохранение `foldedRootIds` в строке «Прочие» в `foldRows`) и дополнить `categoryRows.test.ts`.
- [x] 3.2 Создать чистый модуль `analyticsNavigation.ts` (`collectBranchCategoryIds`, `resolveDrilldownCategoryIds`,
  `buildTransactionsUrl` с `tab`, `category_ids`, `wallet_ids`, `date_from`, `date_to` и без `includeExcluded`) и
  покрыть его unit-тестами `analyticsNavigation.test.ts` (дочерняя категория, корневая категория с/без активного
  фильтра `categoryIds`, «Прочие» с/без активного фильтра, с/без диапазона дат и кошельков).
- [x] 3.3 Обновить `CategoriesMode.tsx`, `CategoryList.tsx` и `CategoryPie.tsx`:
  - разместить в одном ряду `Segmented` (`block`, `flex: 1`) и 2 квадратные кнопки (≥ 44 px, gap 8 px): сортировка с
    иконкой (`arrow-down-wide-narrow` / `arrow-up-narrow-wide`, понятный `aria-label`/`title`, `disabled` в
    «Диаграмма») и «Фильтры» (`funnel`, `Badge`, открывает `AnalyticsFiltersPopup`);
  - отображать панель управления даже при пустом результате (`groups.length === 0`);
  - поддержать оба направления («Расход» и «Доход») с соответствующими подписями, `aria-label` и пустыми состояниями;
  - добавить переход на `/transactions?...` по нажатию на строку категории в «Список» (кроме «По всем категориям») и
    на элемент легенды в «Диаграмма» (включая «Прочие»), оставив саму круговую диаграмму неинтерактивной для
    перехода.
- [x] 3.4 Обновить `dailySpending.ts`, `SpendingChart.tsx` и `SpendingMode.tsx` для поддержки обоих направлений
  («Трата» для `expense` и «Пополнения» для `income`), чтения `bucket.income`/`bucket.expense`, использования общего
  `AnalyticsFiltersPopup` и соответствующих русских подписей/статистики/пустых состояний без добавления переходов в
  операции; обновить `dailySpending.test.ts`, `SpendingMode.test.tsx` и `AnalyticsPage.test.tsx`.

## 4. Frontend: инициализация фильтров операций из URL

- [x] 4.1 Добавить в `frontend/src/features/transactions/operationFilters.ts` парсинг query-параметров URL
  (`hasUrlFilterParams`, `parseOperationFiltersFromUrl` для `category_ids`, `wallet_ids`, `date_from`, `date_to` с
  валидацией `YYYY-MM-DD` и поддержкой пустого выбора `""` -> `[]`) и покрыть тестами в `operationFilters.test.ts`.
- [x] 4.2 Обновить `frontend/src/features/transactions/TransactionsPage.tsx`: инициализировать фильтры целевой
  вкладки (`tab` -> `expense` / `topup`) из query-параметров URL при открытии и навигации, сразу применять их к
  запросу операций и отображать в `Badge` и `OperationFiltersPopup`, а при изменении/сбросе фильтров или переключении
  вкладок очищать устаревшие query-параметры фильтров из URL (`replace: true`).
- [x] 4.3 Дополнить `frontend/src/features/transactions/TransactionsPage.test.tsx` сценариями инициализации фильтров
  из URL для вкладок `expense` и `topup`, отображения счётчика на значке, предзаполнения окна фильтров, очистки
  устаревших query-параметров при правке/сбросе/смене вкладки и устойчивости к некорректным датам.

## 5. Журнал изменений

- [x] 5.1 Добавить краткое пользовательское описание изменений в раздел «Не выпущено» файла `CHANGELOG.md`.

## 6. QualityGate

- [x] 6.1 Выполнить `make format`, `make lint` и `make test` (а также `make test-infra` для проверки SQL-фильтрации в
  PostgreSQL) и убедиться в полном прохождении всех проверок без ошибок и предупреждений.
- [x] 6.2 Пересобрать Docker-образы командами `make be-build` и `make fe-docker-build`, обновить контейнеры командами
  `make be` и `make fe-docker`, проверить ревизию Alembic (без новых миграций), состояние контейнеров и доступность
  backend и frontend по HTTP (сохраняя контейнер PostgreSQL и его том).
- [x] 6.3 Проверить затронутые сценарии smoke-тестами API (`GET /api/workspaces/{workspace_id}/analytics` с
  `wallet_ids`, `category_ids`, пустыми значениями, `type=income`, `type=expense`) и пройти пользовательские сценарии
  в браузере на мобильном (320–390 px, без горизонтальной прокрутки) и широком экранах в светлой и тёмной темах:
  вкладки «Расход» / «Доход», «Категории» / «Трата» / «Пополнения», изоляция фильтров между «Расход» и «Доход»,
  мультивыбор с «Выбрать всё» и «Инвертировать выбор», компактная панель управления в «Категории» (сортировка иконкой,
  `disabled` в «Диаграмма», видимость при пустом результате), быстрый переход из списка категорий и легенды диаграммы
  (включая «Прочие») в `/transactions` с автофильтрацией (и отсутствие перехода при клике на «По всем категориям»,
  саму круговую диаграмму и в режимах «Трата»/«Пополнения»), а также очистку URL-фильтров после их изменения.
