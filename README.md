# MoneyHelper

Личное приложение для ведения финансов в Китае. Монорепозиторий: backend (FastAPI) и frontend (React, PWA).
Приложение в основном используется на телефоне.

## Суть

Живя в Китае, я держу деньги в нескольких кошельках и валютах и веду таблицу доходов и расходов. MoneyHelper
заменяет эту таблицу: кошельки, категории, операции и аналитика.

### Возможности

**Авторизация**
- Регистрация по email (управляется флагом `REGISTRATION_ENABLED`) и вход.
- Сессия — JWT access и refresh в HTTP-only cookies; backend их не хранит, только проверяет подпись и срок.
- Смена пароля и выход завершают сессию на всех устройствах.

**Воркспейсы, кошельки и валюты**
- Воркспейс — изолированное рабочее пространство пользователя со своей основной валютой; кошельки, категории,
  операции и аналитика принадлежат воркспейсу.
- Кошелёк можно подключить к нескольким своим воркспейсам с одинаковой основной валютой: общие пополнения
  и ручные фиксации курса используются для расчёта курса, а расходы, категории и денежные доходы остаются
  в своём воркспейсе. Отключение непоследнего подключения удаляет только локальные расходы, а удаление
  последнего подключения требует подтверждения и удаляет все данные кошелька.
- Примеры кошельков: UPay (USDT), Alipay CNY (2 шт.), WeChatPay CNY (2 шт.), NihaoChina CNY, наличные RUB и др.
- У кошелька ровно одна валюта; она может совпадать с основной валютой воркспейса.
- Пополнение кошелька указывается в двух валютах (валюта воркспейса и валюта кошелька; одна сумма, если они
  совпадают) — по нему считается курс.

**Категории**
- Отдельные категории для доходов и для расходов.
- Иконки есть у категорий и у кошельков. Iconpack — Lucide; в БД хранится имя иконки, общее для backend и frontend.

**Доходы и расходы**
- Каждая операция привязана к конкретному кошельку: пополнение (доход) — в двух валютах, расход — в валюте кошелька.
- В списках доступны поиск по комментарию и множественный выбор кошельков и категорий. Условия объединяются через И.
- Флаг «Не участвует в аналитике» исключает операцию из расчётов; общий переключатель аналитики позволяет включить её обратно.
- Дата операции хранится как локальная календарная дата и время без часового пояса.

**Аналитика**
- Просмотр доходов и расходов в разных разрезах (кошелёк, категория, валюта, период и т. д.); суммы по умолчанию в
  валюте воркспейса, курс — по общим пополнениям подключённых кошельков в пределах дат расходов воркспейса
  и выбранного диапазона анализа.
- Режим «Курс» показывает по датам фактическую цену выбранной валюты в RUB и сумму, минимум, максимум и среднее по
  отображаемым дневным значениям.

## Структура репозитория

```text
.
├── backend/           # FastAPI API (Clean Architecture)
├── frontend/          # React + Ant Design, CSR, PWA (mobile-first, светлая и тёмная темы)
├── docs/tasks/        # файлы задач, которые передаются в OpenSpec (propose / explore)
├── docs/instructions/ # запуск и эксплуатация: backend, frontend, Makefile, деплой, агентные инструкции
├── openspec/          # OpenSpec: конфигурация, спецификации, изменения
├── agents/            # роли агентов: router, planner, backend, frontend, quality_gate
├── .agents/skills/    # skills: общий пайплайн, frontend, versioning, completion, smoke, OpenSpec
├── .claude/           # адаптеры Claude Code: CLAUDE.md, ссылки на skills и команды /opsx:*
├── .cursor/rules/     # адаптер Cursor
├── .docker-compose/   # docker compose: инфраструктура, backend и frontend
├── AGENTS.md          # вход для агентов и разработчиков
└── Makefile           # единая точка входа: сборка, запуск, QualityGate
```

## Технологии (backend)

- Python 3.14, FastAPI, Uvicorn
- SQLAlchemy Core + asyncpg, PostgreSQL, Alembic
- Pydantic / pydantic-settings
- JWT (access + refresh) в cookies, без хранения токенов на сервере; argon2id
- Sentry (опционально)
- uv, pytest, ruff, flake8, mypy

## Технологии (frontend)

- React 19, TypeScript (strict), Vite, полностью CSR
- Ant Design 6, mobile-first, светлая и тёмная темы (режим «как в системе» по умолчанию)
- PWA: установка на домашний экран, оболочка открывается офлайн; данные API не кэшируются
- TanStack Query, react-router, Lucide (иконки), Zod (проверка ответов API в сервисах фич)
- ESLint, Prettier, Vitest + Testing Library, npm

## Документация

Разработка ведётся по spec-driven подходу с [OpenSpec](https://github.com/Fission-AI/OpenSpec): файл задачи
в `docs/tasks/` → `/opsx:explore` или `/opsx:propose` → реализация (`/opsx:apply`) → QualityGate → `/opsx:archive`
по команде пользователя.

- [AGENTS.md](AGENTS.md) — вход для агентов и разработчиков: язык, порядок чтения, роли и skills
- [Общий пайплайн](.agents/skills/project-pipeline/SKILL.md) — процесс разработки по OpenSpec, роли и Git
- [Backend skill](.agents/skills/backend/SKILL.md) — архитектура, API, данные и тесты backend
- [Frontend skill](.agents/skills/frontend/SKILL.md) — правила frontend
- [Версионирование](.agents/skills/versioning/SKILL.md) — журнал изменений и выпуск; история — [CHANGELOG.md](CHANGELOG.md)
- Запуск и эксплуатация: [backend](docs/instructions/backend.md) (в том числе файловое хранилище),
  [frontend](docs/instructions/frontend.md), [команды Makefile](docs/instructions/makefile.md),
  [деплой](docs/instructions/deploy.md), [агентные инструкции по инструментам](docs/instructions/agents.md)
- [backend/README.md](backend/README.md) — описание шаблона backend и переменных окружения
- Основная задача (постановка проекта): [`docs/tasks/001_main_task.md`](docs/tasks/001_main_task.md).
  Дорожная карта и принятые решения: [`docs/tasks/002_roadmap.md`](docs/tasks/002_roadmap.md).
