---
name: frontend
description: Правила frontend MoneyHelper (стек, SOLID, слои, ошибки, авторизация, mobile-first, темы, PWA). Использовать при работах в frontend/.
---

# Frontend MoneyHelper

Канон правил для `frontend/`. Запуск и проверки —
[docs/instructions/frontend.md](../../../docs/instructions/frontend.md).

- React 19 + TypeScript (strict), Vite, полностью CSR (без серверного рендеринга). Каталог `frontend/`, менеджер пакетов — npm
  (зависимости по `package-lock.json`). UI — **Ant Design 6** (`antd`); иконки — только Lucide (`ui/Icon`), пакет
  `@ant-design/icons` не используется. Серверное состояние — TanStack Query, роутинг — react-router.
- Общение с backend — только по HTTP API; токены в cookies выставляет и читает backend, frontend шлёт запросы
  с `credentials: "include"` и не хранит токены в JS/`localStorage`/`sessionStorage`. Единственное исключение по
  `localStorage` — предпочтения интерфейса: тема (`moneyhelper.theme`), выбранный воркспейс
  (`moneyhelper.workspace`) и недавние группы товаров (`moneyhelper.recentProductGroups`).
- Адрес backend — `VITE_API_URL` (`frontend/.env.example`); dev-сервер на порту 5173 (совпадает с `CORS_ORIGINS` backend).
- Принципы SOLID для frontend:
  - **S**: компонент либо отображает (presentational), либо управляет данными (container/hook). Логика — в hooks и чистых функциях (`parseApiError`, `resolveTheme`, `resolveErrorMessage`), не в JSX.
  - **O**: варианты (виды операций, срезы аналитики, пункты навигации, сообщения об ошибках) — через конфигурацию и таблицы (`navItems`, `MESSAGE_BUILDERS`), без цепочек `if`.
  - **L/I**: пропсы компонентов минимальны; компонент получает только то, что использует.
  - **D**: сервисы получают `ApiClient` аргументом, хуки берут его через `useApiClient`, компоненты получают `ToastApi` через `useToast`. Реализации подставляются в `app/App.tsx` и `main.tsx`.
- Структура:

  ```text
  frontend/src/
  ├── app/                # оболочка, маршруты, провайдеры темы, toast и QueryClient, ErrorBoundary, PwaBanners
  ├── features/<feature>/
  │   ├── app/            # точки монтирования экранов (<Feature>Page.tsx), обёртки маршрутов
  │   ├── ui/             # компоненты фичи
  │   ├── hooks/          # состояние, контексты, TanStack Query, ключи и инвалидация кэша
  │   └── services/       # запросы через ApiClient и преобразование ответов, без React и управления кэшем
  ├── api/                # только транспорт: FetchApiClient, ApiClientProvider, ApiError, parseApiError, refreshSession
  ├── types/              # только типы: api/<resource>.ts для DTO, ApiClient, типы ошибок, Page и общие типы UI
  ├── lib/                # функции без React: env, деньги, даты, ошибки, тема, PWA
  ├── hooks/              # общие хуки: useIsMobile, useToast, useThemeMode, useOnlineStatus, usePwaUpdate
  ├── ui/                 # переиспользуемые примитивы: Icon, MoneyInput, CurrencyPicker, PageTabs и др.
  └── test/               # setup, FakeApiClient, toastSpy, matchMedia, renderApp, session (withSession)
  ```

  В корне фичи нет файлов. Разрешены только эти четыре подкаталога, без пустых заглушек для отсутствующих слоёв.
  Не создавай `shared`, `widgets`, `entities`. В `types` используй только `import type`. Исполняемый класс `ApiError`
  находится в `api`, его типы — в `types/ApiError.ts`. Общие слои не импортируют `features` и `app`.
  Границы импортов проверяют ESLint и `src/test/architecture.test.ts`. Сервисы не импортируют экраны, UI и хуки.
  Например, `ui/CurrencyPicker` получает данные через пропсы, а `features/currencies/ui/CurrencyPicker` связывает его с хуком.

  `features/auth/` — инфраструктура маршрутов: `hooks/session.ts` (`useSession`, `SESSION_QUERY_KEY`),
  `RequireAuth`/`GuestOnly` (обёртки маршрутов в `app/routes.tsx`), `LoginPage`/`RegisterPage`, `useLogin`/`useRegister`.
  Выход и смена пароля живут в `features/settings/` (`LogoutButton`, `ChangePasswordForm`), где ими и пользуются.

  Тесты лежат рядом с кодом (`*.test.ts(x)`), API подменяется через `FakeApiClient`. `vi.mock` указывает на модуль,
  который определяет подменяемое имя, а не на баррель (`index.ts`) с его реэкспортом. Frontend-тесты не требуют
  внешней инфраструктуры (ни БД, ни backend, ни сети): все обращения к API в тестах идут через фейковый `ApiClient`.
- **Обработка ошибок обязательна для каждого действия.** Любой запрос к API обрабатывает все ошибки: 400 (включая
  валидацию по полям), 401, 403, 404, 409, 500, сетевые сбои и таймаут. Пользователь всегда получает уведомление (toast);
  молчаливых сбоев быть не должно. Ошибки нормализуются в API-клиенте (`ApiError`), toast по умолчанию показывает
  глобальный обработчик `QueryCache`/`MutationCache` (`app/createQueryClient.ts`, `lib/errors`), а конкретное действие может переопределить
  сообщение (`meta: { errorMessages }`). Backend отдаёт все ошибки, включая 500 и 404, как JSON `{"detail": ...}`
  с CORS-заголовками.
  - Обращения к API — через хуки TanStack Query (`useQuery`/`useMutation`): `queryFn`/`mutationFn` вызывают
    `services` фичи. HTTP-методы, адреса и тела запросов остаются в сервисах. Передавай `signal` из `queryFn` до транспорта.
  - Ответы `ApiClient` в `services` считай `unknown`: проверяй через `parseResponse` и Zod **до** маппинга и записи
    в кэш. Схемы ресурса держи в `services`, сверяй с DTO через `satisfies z.ZodType<Dto>` и с контрактом backend.
    Общие схемы — `lib/apiSchemas.ts`, включая `pageSchema` и `emptySchema` для 204. Суммы и курсы остаются строками.
    Не подменяй проверку приведением типа, не показывай содержимое ответа в ошибках. Добавляй тест отказа
    на некорректном ответе через `FakeApiClient`. Обновляй фикстуры, а не ослабляй обязательность полей.
  - `meta: { silent: true }` отключает глобальный toast; тогда действие **обязано** обработать ошибку само. Для форм с
    ошибками 400 по полям: `silent` + `applyFieldErrors(error, [поля формы])` → сообщения у полей и
    `toast.error(toastMessage)` (в нём остаются сообщения неизвестных форме полей).
  - Ошибки не из API (баги) тоже показываются toast «Что-то пошло не так»; ошибки рендеринга ловит `ErrorBoundary`.
- **Авторизация.** Сессия — обычный запрос (`useSession`, `GET /api/auth/me`), а не React-контекст; у него
  `meta.silent: true`, потому что 401 при первом визите анонима — нормальное состояние, не ошибка. `RequireAuth`
  оборачивает защищённые маршруты (все, кроме `/login` и `/register`), `GuestOnly` — публичные; оба реагируют на
  один и тот же кэш `SESSION_QUERY_KEY`, поэтому редирект всегда один на событие: например, `GuestOnly` сам решает
  «куда» (сохранённый `from` или `/`), а не `LoginPage` — два места, редиректящих по одному и тому же изменению
  кэша, гоняются друг с другом за `router.navigate`.
  - Обновление токена при 401 — `createSingleFlightRefresh` (`api`), передаётся в `FetchApiClient` как
    `onUnauthorized`; несколько запросов, упавших в 401 одновременно, ждут одно обновление, не по одному на каждый.
  - Если обновление не помогло, глобальный обработчик ошибок не зовёт роутер напрямую — он очищает
    `SESSION_QUERY_KEY` (`onUnauthorized` в `createQueryClient`), а `RequireAuth` сам уводит на `/login` тем же кодом,
    что и при обычном заходе без сессии (включая сохранение пути для возврата).
  - Формы входа/регистрации/смены пароля — тот же паттерн `silent` + `applyFieldErrors`, но `kind === "unauthorized"`
    каждая форма показывает своим текстом под свой контекст (неверные учётные данные / неверный текущий пароль),
    а не переиспользует дефолтное «Сессия истекла…».
- **Mobile-first (обязательно).** Приложение в основном используется на телефоне: вёрстка проектируется сначала под
  узкий экран (от 320 px, без горизонтальной прокрутки), затем расширяется.
  - Режим выбирается только хуком `useIsMobile` (порог 768 px, `md` antd), не собственными `matchMedia`.
    Телефон — нижняя панель навигации (не более 5 пунктов), широкий экран — верхняя навигация.
  - Тема antd (`lib/theme/tokens.ts`): высота элементов ≥ 44 px, шрифт ≥ 16 px (без автозума iOS). Не используй
    `size="small"` для интерактивных элементов; расстояние между ними ≥ 8 px.
  - Высота экрана — `100dvh` (не `100vh`); фиксированные элементы у краёв учитывают `env(safe-area-inset-*)`.
  - Формы — в одну колонку, подписи над полями, правильные `type`/`inputMode` (`decimal` для сумм, `email` для email),
    основное действие — кнопка на всю ширину. Модальные окна на телефоне — нижний `Drawer`, а не `Modal`. Вместо
    таблиц на телефоне — списки/карточки. Горизонтальная прокрутка допустима только внутри отдельного компонента
    (например, ряд чипов). Hover не должен быть единственным способом доступа к действию.
- **Вкладки страниц.** Переключение вкладок на страницах приложения выполняется единым компонентом `PageTabs` из
  `ui` на базе `antd` `Segmented` в режиме `block` вместо `antd` `Tabs`.
- **Тёмная и светлая темы.** Режимы `light` / `dark` / `system` (по умолчанию `system`), выбор сохраняется на устройстве.
  Цвета берутся только из токенов antd (`theme.useToken()`) и CSS-переменных (`--app-bg`, `--app-fg`, ...); жёстко
  заданные цвета запрещены. Контраст не ниже WCAG AA в обеих темах. Скрипт в `index.html` применяет тему до загрузки
  бандла и должен совпадать с `resolveTheme` (это проверяет тест).
- **PWA.** `vite-plugin-pwa`: manifest (`lib/pwa/manifest.ts`), иконки из `frontend/public/icon.svg`
  (`make fe-pwa-assets`, результат коммитится), service worker кэширует **только оболочку приложения**. Запросы к API
  никогда не кэшируются (нет `runtimeCaching`): деньги не должны быть устаревшими, а данные пользователя не хранятся в
  кэше; изменение этого правила — отдельная задача. Новая версия применяется только по кнопке «Обновить»
  (`registerType: "prompt"`). В dev-сервере service worker выключен: PWA проверяется через `make fe-preview`. Для
  продакшена нужен HTTPS.
