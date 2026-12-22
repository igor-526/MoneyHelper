# 062. План рефакторинга по эталону TeachLoom

Исходная постановка: [061_refactoring.md](061_refactoring.md). Эталон — `\\wsl.localhost\PresentationMaster\srv\TeachLoom`
(из WSL `MoneyHelper_WSL` доступен через `wsl.exe -d PresentationMaster`).

Это задача-план: здесь фиксируется, что и в каком порядке меняем. OpenSpec-изменения для рефакторинга
не создаются; работа идёт итерациями по фазам ниже.

## Цель

Привести backend, frontend и агентные правила MoneyHelper к паттернам эталона TeachLoom, убрать накопленный мусор
и закрепить новые правила так, чтобы агенты дальше разрабатывали только по ним. Поведение приложения для пользователя
не меняется (кроме явно согласованных пунктов).

## Как устроен эталон (что берём за образец)

- **Агентные правила.** Короткий `AGENTS.md` — только вход. Роли — `agents/{router,planner,backend,frontend,quality_gate}.md`.
  Общий контракт разработки — `.agents/skills/project-pipeline/SKILL.md`, правила UI — `.agents/skills/frontend/SKILL.md`,
  операции — skills `versioning`, `completion`, `smoke`. Эксплуатация и запуск — `docs/instructions/*.md`.
  Ход работы по задаче — `docs/briefs/<задача>.md` (секции ролей, команды с exit code). Правила сформулированы как
  проверяемые запреты: нарушение — **FAIL** у quality_gate даже при зелёных тестах.
- **Backend.**
  - `core/schemas/api/<resource>.py` — только DTO API, импорт только из `core.schemas.api`;
    `core/schemas/projections/` — внутренние схемы (возвраты репозиториев, утилит), импорт из `core.schemas`.
  - `core/protocols/repositories/*_repository_protocol.py` и `core/protocols/utils/*_protocol.py`, классы `*Protocol`,
    импорт только через пакет (`from core.protocols.utils import ...`), внутри пакета — относительные импорты.
  - Сервисы — `core/services/*_service.py`, классы `*Service`; репозитории — `repositories/*_repository.py`.
  - `depends/services.py`, `depends/repositories.py`, `depends/utils.py` — фабрики по видам, а не по сущностям.
  - `utils/` — только инфраструктурные адаптеры (БД, Sentry, внешние сервисы, безопасность). Время и UUID берутся
    напрямую: `datetime.now(UTC)` в сервисах, `default_factory=uuid4` / `default_factory=now` в `Entity`.
  - Публичные сервисы и таблицы импортируются только через пакеты `core.services` и `models`.
- **Frontend.** Слои `src/app`, `src/features`, `src/api`, `src/hooks`, `src/types`, `src/lib`, `src/ui`, `src/test`.
  В `src/features/<feature>/` ровно четыре каталога: `app` (точка монтирования страницы), `ui`, `hooks`, `services`
  (вызовы API с проверкой ответа Zod, `satisfies z.ZodType<Dto>`). Каталоги `shared`, `widgets`, `entities` запрещены.
  `api` — только HTTP-транспорт, `types` — только типы, `lib` — функции без React, `ui` — переиспользуемые примитивы.

## Что из эталона не переносим

- Next.js, App Router и RSC: MoneyHelper остаётся на Vite + react-router (CSR, PWA). Переносим только слои.
- `@ant-design/icons`: остаётся Lucide (`Icon`), иконки категорий и кошельков — имена Lucide.
- Мягкое удаление (`SoftDeleteMixin`): в MoneyHelper удаление физическое.
- Специфика TeachLoom: nginx презентаций, Playwright E2E, отсутствие `environment:` в compose, порты.
- Правило «только `POST`/`DELETE`, без `PUT`/`PATCH`» — меняет контракт 6 маршрутов (`categories`, `fixed_rates`,
  `topups`, `transactions`, `wallets`, `workspaces`); переносится только по отдельному решению (см. «Открытые вопросы»).

## Текущее состояние (факты)

| Область | Сейчас | Цель |
|---|---|---|
| Схемы API | `api/schemas/*.py` (19 файлов), часть типов в `core/schemas/*.py` вперемешку | `core/schemas/api/`, `core/schemas/projections/` |
| Протоколы | 40 классов без суффикса, часть в `core/protocols/`, часть в `repositories/` | `*Protocol`, файлы `*_protocol.py`, пакеты по видам |
| Сервисы, репозитории | `core/services/wallet.py`, `repositories/wallet.py` | `wallet_service.py` / `WalletService`, `wallet_repository.py` |
| Иконки | `core/icons.json` + `core/icons.py` + валидатор `IconName` в схеме | таблица `icons`, сид `seeds/icons.json` с UUID из генератора |
| `utils` | 23 модуля, в т. ч. обёртки `SystemClock`, `UuidGenerator`, `ShanghaiOperationClock` | только инфраструктурные адаптеры |
| `depends` | 20 файлов по сущностям + `providers.py` | `services.py`, `repositories.py`, `utils.py`, `auth.py` |
| Frontend | `src/shared/*`, плоские файлы внутри фич, без Zod | слои эталона, `features/<f>/{app,ui,hooks,services}`, Zod |
| Правила | один `AGENTS.md` на 379 строк, skills только в `.claude/` | структура эталона (роли, skills, instructions, briefs) |

## Фазы работы

1. **Backend: итеративный рефакторинг кода.** Агент правит `backend/src` по этапам 2–6 и сразу вносит новые
   правила в агентские правила. Пользователь смотрит результат и даёт замечания, агент правит. Тесты, линтеры,
   `make format`/`make lint`/`make test`, пересборка образов и QualityGate в этой фазе после каждого цикла
   **не запускаются**; допускается только быстрая проверка импорта приложения.
2. **Backend: тесты и проверки.** После того как пользователь примет код фазы 1: перенос и рефакторинг
   `backend/tests` и `tests/fakes` под новую структуру, `make format`, `make lint`, `make test`, `make test-infra`,
   пересборка образа, миграции, smoke и проверка UI.
3. **Frontend: итеративный рефакторинг кода** (этап 7) — по тем же правилам, что фаза 1.
4. **Frontend: тесты и проверки** — по тем же правилам, что фаза 2.
5. **Закрепление** (этап 8).

Этап 1 (структура агентных правил) выполняется по ходу фаз: правила обновляются в том же цикле, что и код.

## Этапы

Порядок выбран так, чтобы каждый этап был самостоятельным, проходил QualityGate и не держал ветку в сломанном
состоянии. Backend-этапы 2–4 не меняют контракт API и БД; миграция есть только в этапе 5.

### Этап 1. Структура агентных правил

Перенести правила в структуру эталона без изменения их смысла, чтобы следующие этапы сразу правили нужный файл.

1. `AGENTS.md` — короткий вход: язык, порядок чтения, ссылки на роли и skills. `CLAUDE.md` и `.claude/` ссылаются на
   него и на общий каталог skills, без копий правил.
2. Роли `agents/router.md` (основной агент), `agents/planner.md` (OpenSpec), `agents/backend.md`, `agents/frontend.md`,
   `agents/quality_gate.md` с чеклистом FAIL-пунктов.
3. `.agents/skills/project-pipeline/SKILL.md` — общий контракт: DAG `router → planner → backend/frontend → quality_gate`,
   Git, правила архитектуры backend (SOLID, слои, ошибки, деньги, авторизация, сидирование, тесты).
   `.agents/skills/frontend/SKILL.md` — правила UI (mobile-first, темы, PWA, обработка ошибок, слои).
   `.agents/skills/versioning/SKILL.md` — журнал изменений и выпуск; `completion` — архивация и коммит;
   `smoke` — проверка на запущенном приложении.
4. OpenSpec-skills перенести из `.claude/skills/` в `.agents/skills/`, команды `/opsx:*` оставить ссылками.
5. `docs/instructions/{backend,frontend,makefile,deploy}.md` — запуск и эксплуатация (сейчас часть в README и AGENTS.md).
6. `docs/briefs/EXAMPLE.md` — шаблон брифа; бриф заводится на каждую задачу.

Критерий: ни одно действующее правило не потеряно (сверка по пунктам старого `AGENTS.md`), дублей между файлами нет.

### Этап 2. Backend: схемы в `core/schemas`

1. `core/schemas/api/<resource>.py` — все DTO из `api/schemas/` (вход и выход), реэкспорт через
   `core/schemas/api/__init__.py`. Каталог `api/schemas/` удаляется.
2. `core/schemas/projections/<resource>.py` — внутренние схемы: возвраты репозиториев и утилит
   (`receipt_extraction`, `expense_preview_job`, курсы, агрегаты аналитики и т. п.), реэкспорт через `core.schemas`.
3. В корне `core/schemas/` остаётся только `baseschema.py`: `BaseSchema`, общие типы `Money`, `PositiveMoney`,
   `Rate` и их константы точности.
4. Импорты: снаружи только `from core.schemas.api import ...` и `from core.schemas import ...`.
5. Правило фиксируется в `project-pipeline` и чеклисте quality_gate.

Критерий: OpenAPI-схема до и после этапа совпадает (сравнение `openapi.json`).

### Этап 3. Backend: протоколы, сервисы, репозитории — нейминг и пакеты

1. Пакеты протоколов:
   - `core/protocols/repositories/<resource>_repository_protocol.py` — протоколы доступа к данным; узкие протоколы
     одного ресурса (`WalletCounter`, `WalletCurrencyReader`, `WalletUsageChecker`) — в файле своего ресурса;
   - `core/protocols/utils/*_protocol.py` — внешние зависимости и адаптеры (`PasswordHasher`, `TokenIssuer`,
     `TokenVerifier` в `security_protocol.py`, `S3Storage`, `S3UrlBuilder` в `s3_protocol.py`, `ReceiptExtractor`, ...);
   - `core/protocols/strategies/*_protocol.py` — стратегии предметной области (`AnalyticsDimension`, `TopupLegsRule`).
2. Все классы протоколов оканчиваются на `Protocol`, файлы — на `_protocol.py`; импорт только через пакет.
3. Сервисы — `core/services/<name>_service.py`, классы `*Service`, импорт только из `core.services`. Вспомогательные
   модули сервисов без класса-сервиса (`money_validation`, `rate_averaging`, `transaction_kind`, ...) разобрать:
   стратегия — за протокол, функция одного сервиса — в его модуль.
4. Репозитории — `repositories/<resource>_repository.py`; таблицы импортируются только из `models`.
5. Fake-реализации в `tests/fakes/` переименовать синхронно.

Критерий: контракт API и поведение не меняются; ни одного протокола без суффикса и импорта `core.protocols.<module>`.

### Этап 4. Backend: `utils`, время/UUID, `depends`

1. Удалить `Clock`, `IdGenerator`, `OperationClock` и их реализации (`utils/clock.py`, `utils/id_generator.py`,
   `utils/operation_clock.py`), `depends/providers.py`, `tests/fakes/{clock,id_generator}.py`.
   - `Entity.id` — `default_factory=uuid4`, `TimestampMixin.created_at` — `default_factory=lambda: datetime.now(UTC)`.
   - Сервисы берут время напрямую; часовой пояс операций (`Asia/Shanghai`) — константа в `core`.
   - Тесты проверяют свойства (тип, порядок, интервал), а не точное значение времени; где важно точное время,
     сервис принимает момент явным аргументом сценария.
2. `utils/` оставить только для инфраструктурных адаптеров: `database`, `basemodel`, `configure_sentry`, `seeding`,
   `s3`, `openai_receipt_extractor`, `security` (argon2 и JWT), фоновые задачи распознавания.
   HTTP-слой (`origin_check_middleware`, `file_upload_limit_middleware`, `unhandled_error_middleware`,
   `configure_cors`) перенести в пакет верхнего уровня `middlewares/`.
3. `depends/`: `repositories.py` — только фабрики репозиториев через `Depends(get_session)`; `services.py` — только
   фабрики сервисов; `utils.py` — фабрики адаптеров; `auth.py` — текущий пользователь. Профильный сервис внедряется
   в маршрут прямо, зависимость одной операции не попадает в сборку остальных.
4. Правило в `project-pipeline`: «не выносить в `utils` примитивы стандартной библиотеки».

Критерий: удалённых модулей нет в коде и тестах; правило из `AGENTS.md` про `Clock`/`IdGenerator` заменено новым.

### Этап 5. Backend: иконки в БД через сидирование

1. Таблица `icons` (`id` UUID PK, `name` `String(50)` UNIQUE) — модель, миграция Alembic (только схема).
2. `seeds/icons.json` — текущие имена из `core/icons.json`; UUID генерируются скриптом
   (`uv run python -c "import uuid; print(uuid.uuid4())"` в цикле по списку), вручную не придумываются.
   Сид-определение регистрируется в `seeds/__init__.py`, upsert по `id` без удаления.
3. Протокол `IconRepositoryProtocol` (`list_names`, `exists`), репозиторий, сервис `IconService`.
   `GET /api/icons` читает из БД; контракт ответа (`list[str]`, сортировка по имени) не меняется.
4. Проверка имени иконки переносится из pydantic-валидатора `IconName` в сервисы категорий и кошельков:
   неизвестное имя — `ClientError` 400 с понятным `detail`.
5. Удалить `core/icons.py`, `core/icons.json`, `core/schemas/icon.py`; обновить тесты (`test_icon*.py`, smoke).
6. Связь `categories.icon` / `wallets.icon` с `icons` — по решению из «Открытых вопросов».

Критерий: после `make be-migrate` и старта приложения таблица `icons` заполнена, `GET /api/icons` отдаёт прежний
список, создание категории/кошелька с неизвестной иконкой — 400.

### Этап 6. Backend: дополнительные правила эталона (по согласованию)

Кандидаты, каждый — отдельный пункт с автоматической проверкой:

- русский docstring у каждого класса `core/entities` и `core/schemas` и `Field(..., description=...)` у каждого поля
  (описания попадают в OpenAPI), тест `test_model_descriptions`;
- архитектурные тесты: сервисы зависят только от `core.protocols`, нет `select()` вне `repositories`, нет импорта
  `fastapi`/`sqlalchemy`/`settings` в `core`, импорты через пакеты;
- PEP 695 generics, `AsyncGenerator` для `@asynccontextmanager` и generator-зависимостей, `String(length)` вместо `Text`;
- порог покрытия `pytest-cov` ≥ 90% для `src`.

### Этап 7. Frontend: архитектура эталона

1. Общие слои вместо `src/shared/`:
   - `src/api` — `FetchApiClient`, `ApiClientProvider`, `refreshSession`, `parseApiError` (только транспорт);
   - `src/types` — DTO ресурсов (`types/api/<resource>.ts`), `ApiError`/`Page`, типы UI; только `import type`;
   - `src/lib` — функции без React (`env`, форматирование денег/дат, `fieldErrors`, PWA-хелперы);
   - `src/hooks` — общие хуки (`useIsMobile`, `useOnlineStatus`, `usePwaUpdate`);
   - `src/ui` — примитивы (`Icon`, `MoneyInput`, `CurrencyPicker`, `IconPicker`, `PageTabs`, `EmptyState`, ...);
   - `src/app` — оболочка, маршруты, провайдеры (`ThemeProvider`, `ToastProvider`, `QueryClient`, `ErrorBoundary`).
2. Каждая фича — `features/<feature>/{app,ui,hooks,services}` без файлов в корне:
   `app/<Feature>Page.tsx` монтирует экран, `ui` — компоненты, `hooks` — TanStack Query-хуки, `services` — вызовы
   `ApiClient` и Zod-схемы ответов.
3. Добавить `zod`; каждый ответ API проверяется в `services` до передачи в UI, тесты на отказ при неверном ответе.
4. Сохраняются: CSR, PWA (кэш только оболочки), cookies с `credentials`, глобальная обработка ошибок через
   `QueryCache`/`MutationCache`, фейковый `ApiClient` в тестах, mobile-first и темы.
5. Выполнять по частям: 7a — общие слои и `app`; 7b — фичи `auth`, `settings`, `workspaces`; 7c — `wallets`,
   `categories`, `tags`, курсы валют; 7d — `transactions` (включая `ai`), `analytics`, `files`.
6. Правила — в `.agents/skills/frontend/SKILL.md` и ESLint-ограничениях импортов между слоями (если согласовано).

Критерий: `shared/` удалён, в `features/*` нет файлов вне четырёх каталогов, пользовательские сценарии в UI
не изменились (проверка QualityGate в браузере по всем страницам).

### Этап 8. Закрепление

1. Финальная сверка правил с кодом: каждый FAIL-пункт чеклиста quality_gate имеет автоматическую проверку
   или явный ручной шаг.
2. Обновить README (структура репозитория) и `openspec/config.yaml` (контекст проекта под новую структуру).
3. CHANGELOG: пользовательских изменений нет; запись нужна только при изменении контракта API.

## Общие требования ко всем этапам

- Фазы 1 и 3 — итерации «правка → замечания пользователя → правка» без тестов и QualityGate.
- Фазы 2 и 4 — полный QualityGate (`make format`, `make lint`, `make test`, пересборка образов, smoke и проверка UI).
- Рефакторинг не меняет поведение; проверки не ослабляются.
- Агентные правила обновляются в том же цикле, что и код, — правило не опережает и не отстаёт от кода.
- Миграция БД только в этапе 5.

## Решения по итогам итераций

- Роли, skills и инструкции разделены. Брифы не вводим.
- Сохраняем HTTP-методы и совместимость контрактов. Иконки храним по имени без внешнего ключа, проверяем в сервисах.
- Обязательны описания всех Pydantic-моделей и полей, архитектурные тесты и `AsyncGenerator` у асинхронных
  генераторных зависимостей и контекстных менеджеров.
- Сервисы backend зависят только от узких протоколов, все методы которых вызывают; это проверяет архитектурный тест.
- На frontend внедряем Zod и ESLint-ограничения импортов. Проверяем также неверные ответы через `FakeApiClient`.
- Порог покрытия и ограничения строк БД вынесены в задачи [063](063_backend_coverage.md) и [064](064_string_lengths.md).

## Вопросы исходного плана (решения выше)

1. Структура агентных правил: полностью по эталону (роли, skills, instructions, briefs) или один `AGENTS.md`
   с обновлёнными разделами.
2. `PUT` → `POST` для 6 маршрутов изменения: переносить ли правило эталона (ломает контракт API).
3. Связь иконки категории/кошелька с таблицей `icons`: строка без внешнего ключа с проверкой в сервисе, внешний ключ
   по `icons.name` или `icon_id` UUID (меняет контракт API и требует миграции данных). Внешний ключ требует, чтобы
   иконки существовали до проверки ограничения, а сиды применяются уже после миграции.
4. Какие пункты этапа 6 берём.
5. Zod и ESLint-ограничения импортов на frontend.

## Критерии приёмки плана

- План покрывает все пункты `061_refactoring.md`: схемы, протоколы, иконки, utils, frontend, сравнение с эталоном,
  закрепление в правилах.
- Для каждого этапа есть состав работ, границы и проверяемый критерий готовности.
- Открытые вопросы решаются пользователем до начала соответствующего этапа.
