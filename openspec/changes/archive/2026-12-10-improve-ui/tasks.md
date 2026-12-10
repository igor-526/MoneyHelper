## 1. Общие UI-компоненты и модули (`shared/`)

- [x] 1.1 Создать компонент `PageTabs` на базе `antd` `Segmented` (`block`) в `frontend/src/shared/ui/PageTabs/`,
  реэкспортировать из `shared/ui/index.ts` и покрыть unit-тестами (рендер опций, переключение, `aria-label`,
  доступность с клавиатуры).
- [x] 1.2 Создать компонент `SplitIconButton` на базе `Space.Compact` и `Dropdown` в
  `frontend/src/shared/ui/SplitIconButton/` (акцентная левая кнопка `type="primary"`, неакцентная правая кнопка
  `type="default"` с `aria-haspopup="menu"`, одиночный режим без меню), реэкспортировать из `shared/ui/index.ts` и
  покрыть unit-тестами.
- [x] 1.3 Перенести `DateRangeFilter` и `dateRangePresets` из `features/analytics/` в
  `frontend/src/shared/ui/DateRangeFilter/` (с реэкспортом из `shared/ui/index.ts`) и перенести `formatStatistic.ts`
  в `frontend/src/shared/` вместе с их unit-тестами, обновив импорты.

## 2. Навигация и маршрутизация

- [x] 2.1 Удалить пункт «Кошельки» из `frontend/src/app/navItems.ts`, оставив 4 пункта в порядке «Операции»,
  «Курс», «Аналитика», «Настройки».
- [x] 2.2 В `frontend/src/app/routes.tsx` сохранить маршрут `/wallets` под `RequireAuth`/`RequireWorkspace` и заменить
  маршрут `exchange-rates/fixed-rates` на `<Navigate to="/exchange-rates?tab=fixed-rates" replace />`.
- [x] 2.3 Обновить тесты навигации (`AppLayout.test.tsx`) и добавить тест перенаправления `/exchange-rates/fixed-rates`
  на `/exchange-rates?tab=fixed-rates`.

## 3. Настройки и секция воркспейсов

- [x] 3.1 Обновить `WorkspacesSection.tsx` и `WorkspacesSection.module.css`: инкапсулировать карточку `Card` с
  заголовком «Воркспейсы» и кнопкой-иконкой `+` (`aria-label="Создать воркспейс"`, touch-цель ≥ 44 px) в `extra`;
  вывести под списком двухколоночную сетку действий.
- [x] 3.2 Обновить `SettingsPage.tsx`, `SettingsPage.module.css` и `InstallSection.tsx`: передать в `WorkspacesSection`
  кнопки «Кошельки» (`/wallets`) слева и «Категории» (`/categories`) справа; перестроить блок «Общие» в сетку
  `[Тема | Установить]` / `[Сменить пароль | Выйти]` с растягиванием переключателя темы на оба столбца, когда элемент
  установки не отображается.
- [x] 3.3 Обновить и дополнить тесты `SettingsPage.test.tsx`, `WorkspacesSection.test.tsx` и `InstallSection.test.tsx`
  (кнопка `+` в шапке «Воркспейсы», переход на `/wallets` и `/categories`, новый порядок блока «Общие», полная ширина
  `ThemeSwitch` в `standalone` и при недоступности установки).

## 4. Страница «Кошельки»

- [x] 4.1 Обновить `WalletsPage.tsx`: всегда отображать заголовок «Кошельки» (`h3`) со сдвоенной кнопкой
  `SplitIconButton` справа (`+` «Создать кошелёк» и меню `ellipsis` с пунктом «Подключить существующий кошелёк»),
  удалить отдельные крупные кнопки «Создать кошелёк» и «Подключить существующий кошелёк», согласовать `EmptyState` без
  дублирующей кнопки действия.
- [x] 4.2 Обновить и дополнить `WalletsPage.test.tsx` (постоянный заголовок, сдвоенная кнопка на пустом и непустом
  списке, неакцентная кнопка меню, открытие форм создания и подключения существующего кошелька).

## 5. Разделы «Аналитика» и «Курс»

- [x] 5.1 В `features/analytics/` перевести `AnalyticsPage.tsx` на `PageTabs`, удалить режим «Курс» из
  `analyticsModes.ts` (оставить «Категории» и «Трата») и перенести `RateMode.tsx`, `ExchangeRateChart.tsx`,
  `useExchangeRateHistory.ts`, `rateStats.ts` (и их тесты) в `features/exchange-rates/`.
- [x] 5.2 Обновить импорты `exchangeRateHistoryQueryKey` в `features/fixed-rates/useFixedRates.ts`,
  `features/fixed-rates/useFixedRates.test.tsx` и `features/transactions/invalidateOperationCaches.ts`.
- [x] 5.3 В `features/fixed-rates/` выделить `FixedRatesSection` без ссылки «К конвертеру» и дублирующего заголовка
  `h3` для использования во вкладке раздела «Курс».
- [x] 5.4 В `features/exchange-rates/` создать конфигурацию вкладок `exchangeRateTabs.ts` (`calculator` — «Калькулятор»,
  `rate` — «Курс», `fixed-rates` — «Ручные курсы»), выделить `CalculatorTab` (без ссылки «Ручные курсы») и
  `RateHistoryTab` (с `DateRangeFilter`, чекбоксом «Включать операции «Не участвует в аналитике»», подписью периода,
  селекторами валюты и кошелька, графиком и таблицей статистики), обновить `ExchangeRatesPage.tsx` на `PageTabs` с
  синхронизацией query-параметра `?tab=...`.
- [x] 5.5 Обновить и дополнить тесты `AnalyticsPage.test.tsx`, `ExchangeRatesPage.test.tsx`, `RateHistoryTab`
  (бывший `RateMode.test.tsx`), `FixedRatesPage.test.tsx` (включая проверку `?tab=`, fallback на `calculator`, работу
  всех трёх вкладок и инвалидацию кэшей после изменения ручных курсов).

## 6. Раздел «Операции»

- [x] 6.1 Обновить `TransactionsPage.tsx` и `operationKinds.ts`: заменить `antd` `Tabs` на `PageTabs` с сохранением
  `?tab=...`, независимых фильтров (`filtersByTab`) и независимой пагинации (`pageByTab`) для каждой вкладки.
- [x] 6.2 Обновить `OperationsTab.tsx`: в обычном режиме разнести кнопки по краям строки (слева — только «Выбрать
  операции» при наличии выбираемых операций, справа — кнопка добавления, всегда прижатая к правому краю); использовать
  `SplitIconButton` с неакцентной правой кнопкой меню (`type="default"`).
- [x] 6.3 Обновить и дополнить `TransactionsPage.test.tsx` (вкладки на `PageTabs`/`radio`, независимые фильтры и
  пагинация вкладок, расположение кнопок выбора и добавления, прижатие кнопки добавления вправо без выбираемых
  операций, неакцентный стиль кнопки выпадающего меню «AI чек»).
- [x] 6.4 Заменить `WalletSelect` на стандартный `Select` из `antd` в `TransactionForm.tsx`, `TopupForm.tsx`,
  `AiExpenseImport.tsx` и `FixedRateForm.tsx` (в списке выбора кошелька только кошельки текущего воркспейса без кнопок
  «Создать кошелёк» и «Подключить существующий кошелёк»), удалить неиспользуемые `WalletSelect.tsx` и
  `WalletSelect.test.tsx`, дополнить тестами `TransactionForm.test.tsx`, `TopupForm.test.tsx` и
  `FixedRatesSection.test.tsx`.

## 7. Документация и журнал изменений

- [x] 7.1 Зафиксировать в разделе `Frontend` файла `AGENTS.md` правило использования единого компонента вкладок
  `PageTabs` на базе `Segmented` (`block`) из `shared/ui` вместо `antd` `Tabs`.
- [x] 7.2 Добавить краткое пользовательское описание изменений в раздел «Не выпущено» файла `CHANGELOG.md`.

## 8. QualityGate

- [x] 8.1 Выполнить `make format`, `make lint` и `make test` и убедиться в полном прохождении проверок без предупреждений
  и ошибок.
- [x] 8.2 Пересобрать и обновить Docker-образы и контейнеры (`make be-build`, `make fe-docker-build`, `make be`,
  `make fe-docker`), проверить ревизию Alembic (без новых миграций), состояние и доступность backend и frontend по HTTP.
- [x] 8.3 Провести проверку всех затронутых пользовательских сценариев в браузере на мобильном экране (320–390 px, без
  горизонтальной прокрутки) и широком экране в светлой и тёмной темах: навигация (4 пункта), настройки (кнопка `+` в
  заголовке «Воркспейсы», переходы «Кошельки»/«Категории», сетка «Общие» с и без «Установить»), страница «Кошельки»
  (постоянный заголовок, сдвоенная кнопка, создание и подключение, пустой и непустой список), «Курс» (3 вкладки,
  `?tab=`, редирект со старого URL, калькулятор, график курса с фильтрами периода, ручные курсы), «Аналитика» (2
  вкладки), «Операции» (вкладки `Segmented`, разнесённые кнопки, неакцентная кнопка меню AI, отсутствие кнопок
  «Создать кошелёк» и «Подключить существующий кошелёк» в выпадающем списке поля «Кошелёк» форм операций и ручного
  курса).
