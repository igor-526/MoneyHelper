## Контекст и цель

Изменение затрагивает исключительно `frontend/` (React 19, TypeScript strict, Ant Design 6, TanStack Query,
react-router, Lucide через `shared/ui/Icon`). Backend, HTTP-контракты и БД остаются без изменений. Архитектура
проектируется строго по SOLID и правилам `AGENTS.md`: `app → features → shared`, без циклических зависимостей и
лишних перекрёстных импортов между фичами.

## Переиспользуемые компоненты и общие модули (`shared/`)

### 1. Единый компонент вкладок страниц — `PageTabs` (`src/shared/ui/PageTabs/`)

- Оформляется как тонкая типизированная обёртка над `antd` `Segmented<T>` со свойством `block` и реэкспортируется из
  `shared/ui/index.ts`.
- Контракт:
  - `options: readonly { value: T; label: string }[]` (где `T extends string`);
  - `value: T`;
  - `onChange: (value: T) => void`;
  - `ariaLabel: string` (передаётся в `aria-label` компонента `Segmented`).
- Гарантии:
  - Использует стандартные токены темы (`controlHeight: 44`, `fontSize: 16`) без `size="small"` — touch-цель ≥ 44 px.
  - Режим `block` равномерно распределяет вкладки по всей ширине контейнера (2 или 3 коротких названия — «Категории» /
    «Трата», «Расход» / «Пополнение», «Калькулятор» / «Курс» / «Ручные курсы» — помещаются без горизонтальной
    прокрутки на 320 px; при необходимости задаётся аккуратный перенос или усечение внутри сегмента, чтобы текст не
    вызывал переполнение строки).
  - Полностью использует токены `antd` для светлой и тёмной тем.
  - Клавиатурная навигация и роли `radiogroup`/`radio` предоставляются `antd` `Segmented`.
- Применяется на всех трёх экранах с вкладками: `AnalyticsPage`, `TransactionsPage`, `ExchangeRatesPage`. Внедрение
  нового варианта вкладки в любом из экранов сводится к добавлению записи в конфигурационную таблицу экрана
  (принцип открытости/закрытости).

### 2. Сдвоенная кнопка-иконка — `SplitIconButton` (`src/shared/ui/SplitIconButton/`)

- Инкапсулирует единый паттерн компактного основного действия с дополнительным выпадающим списком, общий для
  «Операций» и «Кошельков» (SRP + OCP), и реэкспортируется из `shared/ui/index.ts`.
- Контракт:
  - Основное действие: `label: string` (`aria-label` и `title`), `icon?: string` (по умолчанию `"plus"`),
    `onClick: () => void`, опционально `disabled?: boolean`.
  - Дополнительное меню (опционально): `menuLabel?: string` (`aria-label` и `title` для кнопки меню),
    `menuItems?: MenuProps["items"]`, `onMenuClick?: MenuProps["onClick"]`.
- Рендеринг:
  - Левая кнопка: `<Button type="primary" icon={<Icon name={icon} />} aria-label={label} title={label} onClick={onClick} />`.
  - Если `menuItems` непустой — оборачивается в `<Space.Compact>` и дополняется справа кнопкой
    `<Button type="default" icon={<Icon name="ellipsis" />} aria-label={menuLabel} title={menuLabel} aria-haspopup="menu" />`
    внутри `<Dropdown trigger={["click"]} menu={{ items: menuItems, onClick: onMenuClick }}>`.
  - Правая кнопка намеренно имеет `type="default"` (не акцентный цвет), визуально совпадая с обычными кнопками-иконками
    вроде «Выбрать операции».
  - Если `menuItems` пустой или не передан — отображается только одиночная акцентная кнопка `type="primary"` (например,
    на вкладке «Пополнение» или при отключённом AI-распознавании чеков).
  - Оба элемента сохраняют стандартную высоту ≥ 44 px и контраст в светлой и тёмной темах.

### 3. Разделение общих утилит между `analytics` и `exchange-rates`

Чтобы после переноса графика курса из `features/analytics` в `features/exchange-rates` фичи не зависели друг от друга:

- `DateRangeFilter` и `dateRangePresets` (с типами `DateRange`, `DateRangePreset`, функцией `findActivePreset`)
  переносятся из `features/analytics/` в `shared/ui/DateRangeFilter/` и реэкспортируются из `shared/ui/index.ts`.
- `formatStatisticUnits` (десятичное округление половины от нуля для статистических таблиц) переносится из
  `features/analytics/formatStatistic.ts` в `shared/lib/formatStatistic.ts` (или `shared/ui/` по существующей
  структуре `shared/`), чтобы её использовали и `features/analytics/spendingStats.ts`, и
  `features/exchange-rates/rateStats.ts`.
- Общий тип периода `DateRangeQuery` (`{ dateFrom?: string; dateTo?: string; includeExcluded?: boolean }`) описывается
  в `shared/ui/DateRangeFilter/` (либо независимо в каждой фиче, так как интерфейс узкий — принцип ISP).

## Проектирование изменений по экранам

### 1. Навигация и маршрутизация (`src/app/navItems.ts`, `src/app/routes.tsx`)

- `navItems` сокращается до 4 пунктов в фиксированном порядке:
  1. `transactions` — `/transactions` («Операции», `banknote`)
  2. `exchange-rates` — `/exchange-rates` («Курс», `coins`)
  3. `analytics` — `/analytics` («Аналитика», `trending-up`)
  4. `settings` — `/settings` («Настройки», `settings`)
- Пункт `wallets` удаляется из `navItems` — он исчезает одновременно из нижней панели (`MobileShell`) и из верхнего
  меню (`DesktopShell`).
- В `routes.tsx`:
  - Маршрут `wallets` остаётся внутри `RequireAuth → AuthenticatedLayout (RequireWorkspace → AppLayout)`.
  - Маршрут `exchange-rates/fixed-rates` заменяется на `<Navigate to="/exchange-rates?tab=fixed-rates" replace />`.
    Так сохраняется обратная совместимость закладок и ссылок без дублирования отдельной страницы.
  - Корневой маршрут `/` по-прежнему ведёт на `/transactions` с `replace`.

### 2. Страница настроек и секция воркспейсов (`features/settings/`, `features/workspaces/`)

- **Блок «Воркспейсы» (`WorkspacesSection.tsx`, `WorkspacesSection.module.css`)**:
  - `WorkspacesSection` инкапсулирует собственную карточку `Card` (`title={<Typography.Title level={4} style={{ margin: 0 }}>Воркспейсы</Typography.Title>}`), чтобы состояние `WorkspaceForm` оставалось локальным для `WorkspacesSection` (SRP), а кнопка создания воркспейса располагалась непосредственно в `Card` `extra` (в правой части рамки заголовка напротив «Воркспейсы»).
  - Кнопка создания воркспейса в `extra`: `<Button aria-label="Создать воркспейс" title="Создать воркспейс" icon={<Icon name="plus" />} onClick={openCreate} />` — стандартный размер темы (`≥ 44 px`), без `size="small"`.
  - Внизу карточки под списком воркспейсов сохраняется двухколоночная сетка `.actions` (`grid-template-columns: repeat(2, minmax(0, 1fr))`, `gap: 8px`), в которую передаются действия текущего воркспейса:
    - столбец 1 — кнопка «Кошельки» (`navigate("/wallets")`);
    - столбец 2 — кнопка «Категории» (`navigate("/categories")`).
  - Текущее выделение активного воркспейса рамкой, переключение по клику на неактивную строку и иконки «Переименовать»/«Удалить» остаются неизменными.
- **Блок «Общие» (`SettingsPage.tsx`, `SettingsPage.module.css`, `InstallSection.tsx`)**:
  - Выделяется чистая функция проверки видимости установки (например, `hasInstallUi({ isStandalone, canInstall, isIos })`,
    возвращающая `!isStandalone && (canInstall || isIos)`), которая используется и в `InstallSection`, и в `SettingsPage`
    (единый источник истины).
  - Сетка `.actions` остаётся двухколоночной (`grid-template-columns: repeat(2, minmax(0, 1fr))`, `gap: 8px`,
    `align-items: start`), порядок дочерних блоков в DOM и визуальной сетке меняется на:
    1. Строка 1, столбец 1 — контейнер переключателя темы (`ThemeSwitch`, три иконки без видимой подписи «Тема»).
    2. Строка 1, столбец 2 — `InstallSection` (кнопка «Установить» или инструкция Safari на iOS), если `hasInstallUi` истинно.
    3. Строка 2, столбец 1 — `ChangePasswordForm` («Сменить пароль»).
    4. Строка 2, столбец 2 — `LogoutButton` («Выйти»).
  - Когда `hasInstallUi` ложно (`isStandalone` или браузер не предлагает установку и не iOS), `InstallSection` не
    рендерится, а контейнер `ThemeSwitch` получает модификатор `.themeFull { grid-column: 1 / -1; }`, растягиваясь на
    всю ширину первой строки без пустой ячейки справа.
  - Под сеткой сохраняется вывод версии интерфейса (`Версия ${__APP_VERSION__}`).

### 3. Страница «Кошельки» (`features/wallets/WalletsPage.tsx`)

- Пока идёт первичная загрузка (`walletsQuery.isPending`), отображается `Spin`, как и ранее.
- После загрузки в верхней строке страницы **всегда** (и при пустом, и при непустом списке) рендерится заголовок
  `Flex justify="space-between" align="center" gap={8}`:
  - слева — `<Typography.Title level={3} style={{ margin: 0 }}>Кошельки</Typography.Title>`;
  - справа — `<SplitIconButton label="Создать кошелёк" onClick={openCreate} menuLabel="Дополнительные действия" menuItems={[{ key: "attach", label: "Подключить существующий кошелёк", icon: <Icon name="wallet" /> }]} onMenuClick={() => setAttachOpen(true)} />`.
- Прежние полноразмерные кнопки «Создать кошелёк» и «Подключить существующий кошелёк» со страницы удаляются.
- При пустом списке (`wallets.length === 0`) под строкой заголовка отображается `<EmptyState icon="wallet" title="Кошельков пока нет" description="Создайте новый кошелёк или подключите существующий с помощью кнопки выше." />` — без отдельной кнопки `action` внутри `EmptyState`, чтобы не дублировать сдвоенную кнопку в заголовке и сохранять равнодоступность обоих сценариев (создания и подключения).
- Формы `WalletForm` и `AttachWalletForm`, карточки `WalletCard` и все предупреждения отключения/удаления работают без
  изменений.

### 4. Разделы «Курс» (`/exchange-rates`) и «Аналитика» (`/analytics`)

- **Упрощение «Аналитики» (`features/analytics/`)**:
  - Из `analyticsModes.ts` удаляется режим `rate` («Курс»); остаются `categories` («Категории», по умолчанию) и
    `spending` («Трата»).
  - `AnalyticsPage.tsx` переходит с прямого `Segmented` на `PageTabs`.
  - Файлы `RateMode.tsx`, `ExchangeRateChart.tsx`, `useExchangeRateHistory.ts`, `rateStats.ts` и их тесты переносятся
    в `features/exchange-rates/`.
- **Объединение раздела «Курс» (`features/exchange-rates/` и `features/fixed-rates/`)**:
  - В `features/exchange-rates/exchangeRateTabs.ts` задаётся конфигурационная таблица `EXCHANGE_RATE_TABS` (OCP, без
    ветвления в JSX):
    1. `key: "calculator"`, `label: "Калькулятор"`, `Panel: CalculatorTab` (по умолчанию);
    2. `key: "rate"`, `label: "Курс"`, `Panel: RateHistoryTab`;
    3. `key: "fixed-rates"`, `label: "Ручные курсы"`, `Panel: FixedRatesSection`.
  - `findExchangeRateTab(key: string | null)` возвращает найденную вкладку или вкладку по умолчанию (`calculator`).
  - `ExchangeRatesPage.tsx`:
    - читает активную вкладку из `searchParams.get("tab")` и переключает через `setSearchParams({ tab: key }, { replace: true })`;
    - отображает заголовок `Typography.Title level={3}` «Курс», под ним `PageTabs` (`ariaLabel="Раздел курса"`), а ниже
      активную панель `<tab.Panel />`;
    - прежняя текстовая ссылка «Ручные курсы» удаляется.
  - `CalculatorTab.tsx` (выделена из прежнего `ExchangeRatesPage.tsx`): загрузка `useExchangeRates()`, выбор валюты и
    источника курса, двусторонний пересчёт `ConversionFields`, подсказки об отсутствии валютных кошельков и курса.
  - `RateHistoryTab.tsx` (перенесённый `RateMode` с собственными контролами периода):
    - хранит локальное состояние `dateRange: DateRange | null` (по умолчанию `null` — весь период) и
      `includeExcluded: boolean` (по умолчанию `false`);
    - отображает `DateRangeFilter`, `Checkbox` («Включать операции «Не участвует в аналитике»», `minHeight: 44`),
      подпись периода («Весь период» / «Выбранный период»), селекторы «Валюта» и «Кошелёк», график `ExchangeRateChart`
      с рядами кошельков и ручными парами, и таблицу `Статистика курса` (`rateStats`);
    - сбрасывает выбранные валюту и кошелёк при смене `workspaceId` (через `key={workspaceId}`).
  - `FixedRatesSection.tsx` в `features/fixed-rates/` (рефакторинг `FixedRatesPage.tsx`):
    - сохраняет весь функционал добавления, списка, редактирования, удаления ручных курсов и подсказку при
      невозможности создания;
    - убирает ссылку «К конвертеру» и дублирующий заголовок `h3` «Ручные курсы» (общий заголовок «Курс» уже на
      `ExchangeRatesPage`).
  - **Кэш и инвалидация**: `exchangeRateHistoryQueryKey(workspaceId)` сохраняет прежний ключ
    `["exchange-rate-history", workspaceId]`, но экспортируется из `features/exchange-rates/useExchangeRateHistory.ts`.
    Импорты в `features/fixed-rates/useFixedRates.ts` и `features/transactions/invalidateOperationCaches.ts` обновляются
    на новый путь; `invalidateSharedWalletCaches.ts` продолжает инвалидировать `"exchange-rate-history"` и
    `"exchange-rates"` без изменений.

### 5. Раздел «Операции» (`/transactions`)

- **`TransactionsPage.tsx`**:
  - Заменяет `antd` `Tabs` на `PageTabs` (`ariaLabel="Тип операции"`) с конфигурацией `OPERATION_KINDS` (`expense` —
    «Расход», `topup` — «Пополнение»).
  - Сохраняет query-параметр `?tab=...` (`replace: true`) и fallback неизвестного значения на `expense`.
  - Хранит в состоянии страницы как `filtersByTab: Record<string, OperationFiltersState>`, так и
    `pageByTab: Record<string, number>`, передавая в `<kind.Panel key={kind.key} filters={...} page={...} onPageChange={...} />`.
    При изменении фильтров вкладки её страница сбрасывается на `1`. Это сохраняет независимые фильтры и пагинацию
    каждой вкладки без рендера скрытых панелей и без лишних сетевых запросов неактивной вкладки.
  - Панель поиска и кнопка «Фильтры» (`Badge` + кнопка с иконкой `funnel`) сохраняются над `PageTabs`.
- **`OperationsTab.tsx`**:
  - В обычном режиме (`!selectionMode`) строка действий под вкладками оформляется как
    `Flex align="center" gap={8}` (с `justify="space-between"` и `marginInlineStart: "auto"` на правом элементе):
    - слева — только кнопка входа в режим выбора («Выбрать операции», иконка `list-checks`), отображаемая только если на
      текущей странице есть хотя бы одна выбираемая операция (`items.some((item) => !item.linked_expense_id)`);
    - справа — `SplitIconButton` для добавления операции:
      - левая кнопка `+` (`type="primary"`, `aria-label="Добавить"`, `title="Добавить"`);
      - на вкладке расходов при `aiEnabled && workspace` правая кнопка `ellipsis` (`type="default"`,
        `aria-label="Варианты добавления"`, `title="Варианты добавления"`, меню с пунктом «AI чек»);
      - в остальных случаях правая кнопка меню не рендерится.
    - При отсутствии кнопки «Выбрать операции» кнопка добавления остаётся прижатой к правому краю строки.
  - Режим выбора (`selectionMode === true`) сохраняет текущее поведение и набор кнопок-иконок («Перенести», «Удалить»,
    «Отменить выбор»).
- **Выбор кошелька в формах операций и ручного курса (`TransactionForm.tsx`, `TopupForm.tsx`, `AiExpenseImport.tsx`,
  `FixedRateForm.tsx`)**:
  - Вместо обёртки `WalletSelect` с `popupRender` используется стандартный компонент `Select` из `antd`: в выпадающем
    списке отображаются только кошельки текущего воркспейса без кнопок «Создать кошелёк» и «Подключить существующий
    кошелёк» (управление кошельками выполняется на странице `/wallets`).
  - Неиспользуемые `features/wallets/WalletSelect.tsx` и `features/wallets/WalletSelect.test.tsx` удаляются.

## Mobile-first, темы и доступность

- Ширина от 320 px: все новые и обновлённые строки действий (`Flex justify="space-between"`, двухколоночные сетки
  `minmax(0, 1fr)`, `PageTabs` с `block`, `SplitIconButton`) не создают горизонтальной прокрутки страницы.
- Touch-цели ≥ 44 px: нигде для интерактивных элементов не используется `size="small"`; кнопка `+` в шапке `Card`
  «Воркспейсы», кнопки `SplitIconButton` и сегменты `PageTabs` наследуют `controlHeight: 44`.
- Темы: жёстко заданные цвета не добавляются; используются только токены `antd` и существующие CSS-переменные.
- Доступность: все кнопки-иконки снабжены осмысленными `aria-label` и `title`; кнопки выпадающих меню имеют
  `aria-haspopup="menu"`; переключение вкладок доступно с клавиатуры.
- Стандарт вкладок (`PageTabs` на базе `Segmented` с `block` вместо `antd` `Tabs`) фиксируется в разделе Frontend файла
  `AGENTS.md`.

## План проверки

- Unit- и компонентные тесты (vitest + Testing Library + `FakeApiClient`):
  - новые тесты для `PageTabs` и `SplitIconButton`;
  - обновление `AppLayout.test.tsx`, `SettingsPage.test.tsx`, `WorkspacesSection.test.tsx`, `WalletsPage.test.tsx`,
    `AnalyticsPage.test.tsx`, `ExchangeRatesPage.test.tsx`, `FixedRatesSection.test.tsx`, `TransactionsPage.test.tsx`,
    `TransactionForm.test.tsx`, `TopupForm.test.tsx` и
    тестов перенесённого `RateHistoryTab` (`RateMode.test.tsx`, `rateStats.test.ts`, `useExchangeRateHistory.test.tsx`);
  - проверка отсутствия регрессий по редиректу `/exchange-rates/fixed-rates` и инвалидации кэшей (`useFixedRates.test.tsx`,
    `invalidateOperationCaches`).
- QualityGate: `make format`, `make lint`, `make test`, пересборка и обновление контейнеров Docker, проверка API и
  прохождение всех затронутых сценариев в браузере (мобильный экран 320–390 px и широкий экран, светлая и тёмная темы).
