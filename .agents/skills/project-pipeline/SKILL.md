---
name: project-pipeline
description: Ведение задач MoneyHelper по ролям router, planner, backend, frontend и quality_gate; Git и правила backend. Использовать при разработке и проверке изменений проекта.
---

# Агентный пайплайн MoneyHelper

## Общий контракт

- Конфигурация OpenSpec — `openspec/config.yaml`. Изменения — `openspec/changes/`, спецификации — `openspec/specs/`.
- Каждая новая фича сопровождается unit-тестами и, если добавляет эндпоинт или меняет запуск приложения, smoke-тестом.
- Не отключай правила линтера и не правь конфигурацию ради прохождения проверок без явной просьбы.
- Код должен быть чистым и однообразным: следуй существующему стилю, не оставляй мёртвый код и лишние комментарии.
- Правила UI — [frontend skill](../frontend/SKILL.md). Запуск и эксплуатация — `docs/instructions`:
  [backend](../../../docs/instructions/backend.md), [frontend](../../../docs/instructions/frontend.md),
  [Makefile](../../../docs/instructions/makefile.md), [деплой](../../../docs/instructions/deploy.md).

## DAG и возвраты

`router → planner → backend / frontend → quality_gate → PASS`

1. Пользователь описывает задачу напрямую. Основной агент ([router](../../../agents/router.md)) координирует
   субагентов, уточняет формулировку задачи по контексту проекта и сохраняет её в `docs/tasks/`. В файле
   фиксируются цель, требования и критерии приёмки.
2. Первый субагент ([planner](../../../agents/planner.md)) готовит изменение OpenSpec по файлу задачи.
3. После подготовки изменения другие субагенты реализуют его. Для backend и frontend назначай отдельных
   субагентов ([backend](../../../agents/backend.md), [frontend](../../../agents/frontend.md)). Основной агент
   согласует их работу и проверяет результат на соответствие задаче.
4. Отдельный субагент, который не участвовал в реализации, проводит QualityGate
   ([quality_gate](../../../agents/quality_gate.md)). При обнаружении проблем основной агент поручает исправления
   исполнителям и организует повторную проверку.
5. После выполнения задачи изменение OpenSpec остаётся открытым для пользовательской проверки. Архивация, коммит
   и выпуск — только по явной команде пользователя: [completion](../completion/SKILL.md),
   [versioning](../versioning/SKILL.md).

## Git

- Просматривать состояние репозитория и diff можно в ходе работы. Любые операции, изменяющие состояние Git,
  выполняй только по явной команде пользователя.
- Не выполняй `git push` и не сливай изменения в ветку `release`.

## Backend

### Структура


```text
backend/
├── src/
│   ├── main.py            # создание FastAPI, lifespan, глобальные обработчики ошибок
│   ├── settings.py        # настройки из окружения (pydantic-settings)
│   ├── api/               # HTTP-слой: только роутеры и обработчики ошибок
│   ├── middlewares/       # ASGI-middleware и настройка CORS, подключаются в main.create_app()
│   ├── core/              # ядро (бизнес-логика, не зависит от FastAPI и SQLAlchemy)
│   │   ├── entities/      # доменные сущности (Entity, TimestampMixin), доменные enum и инварианты
│   │   ├── schemas/       # baseschema.py: BaseSchema и общие типы (Money, PositiveMoney, Rate)
│   │   │   ├── api/       # только DTO API: входы и выходы эндпоинтов, по файлу на ресурс
│   │   │   └── projections/ # только внутренние схемы: возвраты репозиториев, утилит, сервисов
│   │   ├── protocols/     # только интерфейсы (typing.Protocol), классы *Protocol, файлы *_protocol.py
│   │   │   ├── repositories/ # <resource>_repository_protocol.py — доступ к данным
│   │   │   ├── utils/     # внешние зависимости и адаптеры: s3_protocol.py, security_protocol.py, ai_protocol.py
│   │   │   └── strategies/ # стратегии предметной области
│   │   ├── services/      # <name>_service.py с классом <Name>Service — сценарии использования
│   │   ├── strategies/    # реализации протоколов из core/protocols/strategies
│   │   └── exceptions/    # AppError → ClientError → AlreadyExistsError и т. д.
│   ├── depends/           # composition root: repositories.py, services.py, utils.py, auth.py
│   ├── models/            # SQLAlchemy Core таблицы
│   ├── repositories/      # <resource>_repository.py с классом <Resource>Repository на SQLAlchemy Core
│   ├── migration/         # Alembic (versions/ — только схема, без данных)
│   ├── seeds/             # справочные данные в JSON (явные UUID), применяются при старте
│   └── utils/             # только инфраструктурные адаптеры: БД, Sentry, сидирование, s3.py, security.py, ai.py
├── tests/                 # зеркалит src; unit/, api/, smoke/ — без БД; infrastructure/ — с БД; fakes/ — fake-реализации
├── pyproject.toml         # зависимости и конфигурация ruff/pytest/basedpyright
└── Makefile               # format, lint, test, test-unit, test-smoke, test-infra
```

Импорты идут от корня `src` (`from core.exceptions import AppError`), а не относительные между слоями.
Пакеты первого уровня перечислены в `tool.ruff.lint.isort.known-first-party`; при добавлении нового — допиши его туда.

**Импорт только через пакеты.** Снаружи пакета импортируется только его `__init__.py` (реэкспорт с `__all__`),
внутри пакета — относительные импорты. Разрешено: `from core.entities import ...`, `from core.schemas import ...`,
`from core.schemas.api import ...`, `from core.protocols.repositories|utils|strategies import ...`,
`from core.services import ...`, `from core.strategies import ...`, `from repositories import ...`,
`from models import ...`, `from middlewares import ...`. Запрещено: `from core.services.wallet_service import ...`,
`from core.protocols.repositories.wallet_repository_protocol import ...`, `from repositories.wallet_repository import ...`,
`from models.wallet import ...`, `from core.exceptions.base import ...` и любые другие обращения к модулю внутри
чужого пакета. Абсолютный импорт собственного пакета (`from core.entities.base import ...` внутри `core/entities`,
`from models.types import ...` внутри `models`) тоже запрещён — только относительный. `core/protocols/__init__.py`
пустой: протоколы импортируются из подпакетов.

#### Направление зависимостей

`api → depends → core ← repositories`. `core` ничего не знает об `api`, `models`, `repositories` и FastAPI.
`repositories` реализуют `core.protocols`; `models` используются только в `repositories` и `migration`.

### Архитектура: SOLID (обязательна)

Агент **всегда** проектирует и пишет код по SOLID. Скелет проекта строится по этим правилам; отступления
допустимы только с обоснованием в `design.md` изменения OpenSpec.

**S — единственная ответственность.** У класса или модуля одна причина для изменения.
- Роутер только транслирует HTTP; сервис — один сценарий или связная группа сценариев одной сущности;
  репозиторий — только доступ к данным одной сущности; схема — только форма данных.
- Сервис не знает про HTTP-коды, cookies, `Request`/`Response`; репозиторий не содержит бизнес-правил.
- Файл на сущность в каждом слое: `core/entities/wallet.py`,
  `core/protocols/repositories/wallet_repository_protocol.py`, `core/services/wallet_service.py`,
  `repositories/wallet_repository.py`, `models/wallet.py`, `api/wallets.py`. Не сваливай разные сущности в один файл.
  `depends/` — исключение: фабрики сгруппированы по виду (`repositories.py`, `services.py`, `utils.py`, `auth.py`).

**O — открытость/закрытость.** Расширяем новым кодом, а не правкой работающего.
- Новое поведение — новая реализация протокола или новый сервис, а не ещё один `if` в существующем.
- Варианты поведения (виды операций, срезы аналитики, способы расчёта курса) оформляются стратегиями за протоколом
  и регистрируются в одном месте, а не разветвляются по коду через `if type == ...`. Протокол стратегии —
  `core/protocols/strategies/*_protocol.py`, реализации — `core/strategies/`.

**L — подстановка Барбары Лисков.** Любая реализация протокола заменима без изменения поведения вызывающего кода.
- Репозиторий в тестах (in-memory/fake) и в проде (SQLAlchemy) ведут себя одинаково: те же исключения,
  те же возвращаемые типы, те же правила для «не найдено».
- Реализация не ужесточает предусловия и не бросает исключений, не описанных в протоколе.

**I — разделение интерфейсов.** Протоколы узкие и ориентированы на потребителя.
- Не делай «god-протокол» `Repository` со всеми методами; выделяй по потребностям
  (`WalletCounterProtocol`, `WalletCurrencyReaderProtocol`), если потребители используют разные подмножества.
  Узкие протоколы одного ресурса лежат в файле этого ресурса (`wallet_repository_protocol.py`), а не по файлу на протокол.
- Сервис зависит только от тех протоколов и только от тех методов, которые ему нужны: каждый метод протокола
  зависимости вызывается этим сервисом. Широкий протокол ресурса собирается наследованием из узких
  (`WalletRepositoryProtocol(WalletByIdReaderProtocol, WalletCounterProtocol, Protocol)`) и нужен только потребителю,
  который действительно использует его целиком; протокол без потребителя не заводится.

**D — инверсия зависимостей.**
- `core` зависит от абстракций (`core/protocols`), а не от SQLAlchemy, FastAPI, `settings` или `utils`.
- Конкретные реализации создаются и связываются только в `depends/` (composition root). Внутри `core` и `api`
  нет `SomeRepository()` и обращений к глобальным синглтонам (`settings`, `engine`) — зависимости приходят через конструктор.
- Хеширование паролей, подпись JWT, файловое хранилище и AI — зависимости за протоколами из
  `core/protocols/utils` (`PasswordHasherProtocol`, `TokenIssuerProtocol`, `S3StorageProtocol`, ...).
  Примитивы стандартной библиотеки (время, UUID) за протоколы не прячутся.

**Как добавлять фичу (порядок работы):**
1. `core/entities` — сущность и инварианты.
2. `core/protocols/<вид>/*_protocol.py` — узкие протоколы репозиториев и внешних зависимостей.
3. `core/services/<name>_service.py` — сценарий; тест на fake-репозиториях.
4. `models` + миграция Alembic; `repositories/<resource>_repository.py` — реализация протокола.
5. `core/schemas/api` и `api` — контракт и роутер; фабрики в `depends/repositories.py` и `depends/services.py`.
6. unit-тесты, smoke-тест эндпоинта, QualityGate.

Нарушения, на которых ревью останавливается, перечислены в
[чеклисте quality_gate](../../../agents/quality_gate.md#нарушения-архитектуры-backend).

### Паттерны

**Слои и ответственность**
- `api/` — только HTTP: разбор запроса, вызов сервиса, формирование ответа. Никакой бизнес-логики и SQL.
- `core/services/` — бизнес-логика; работает с репозиториями через протоколы из `core/protocols/`. Один файл —
  один публичный класс `*Service`; вспомогательная функция одного сервиса — приватная (`_name`) в его модуле;
  сервис, которому нужен другой сервис, получает его конкретный класс через конструктор (внутри пакета —
  `from .transaction_service import TransactionService`), без протокола-посредника: протоколы нужны только для того,
  что реализуется вне `core` (репозитории, адаптеры), и для стратегий с несколькими реализациями;
  логика, общая для нескольких сервисов, — отдельный `*Service` с зависимостями через конструктор или доменная
  функция в `core/entities`, если она не обращается к репозиториям.
- `repositories/` — единственное место с SQL (SQLAlchemy Core, без ORM-сущностей). Возвращают доменные сущности.
- `depends/` — единственное место, где сервисы связываются с конкретными репозиториями и сессией. Файлы по виду:
  `repositories.py` — только фабрики репозиториев от сессии; `utils.py` — фабрики адаптеров и параметров из окружения
  (`settings` читают только они, `utils/`, `main.py` и `migration/env.py`); `services.py` — только фабрики
  сервисов; `auth.py` — текущий пользователь. Классы-реализации и протоколы в `depends/` не объявляются. Роутер получает профильный сервис напрямую; зависимость одной операции
  не попадает в сборку остальных. Фоновые задачи и сидирование используют те же фабрики из `depends/`.
- Асинхронные зависимости FastAPI с `yield` и функции под `@asynccontextmanager` аннотируй как
  `AsyncGenerator[T]` из `collections.abc`, а не `AsyncIterator[T]`. `T` — тип значения в `yield`:
  `AsyncSession` для `get_session`, `ExpenseBatchService` для `get_expense_batch_service`, `None` для `lifespan`.
- `utils/` — только инфраструктурные адаптеры (БД, Sentry, сидирование, S3, OpenAI, безопасность, cookies сессии
  в `utils/session_cookies.py`, фоновые задачи). Протоколы, которые адаптеры принимают или реализуют, лежат в
  `core/protocols/`, а не рядом с адаптером. `api/` и `core` не читают `settings`.
- Протоколы и адаптеры группируются по внешней системе или области, а не по файлу на класс: один модуль адаптеров
  `utils/<область>.py` и один модуль протоколов `core/protocols/utils/<область>_protocol.py`. Сейчас это `s3`
  (`S3Storage`, `S3UrlBuilder` и `S3ObjectReaderProtocol`, `S3ObjectWriterProtocol`, `S3StorageProtocol`,
  `S3UrlBuilderProtocol`), `security` (`Argon2PasswordHasher`, `JwtTokenService` и `PasswordHasherProtocol`,
  `TokenIssuerProtocol`, `RefreshTokenVerifierProtocol`) и `ai` (адаптеры
  OpenAI в `utils/ai.py` и `ReceiptExtractorProtocol` в `core/protocols/utils/ai_protocol.py`;
  fake — `tests/fakes/ai.py`). Протоколы внутри модуля остаются узкими:
  потребитель зависит только от нужного ему.
  Middleware и настройка CORS — в пакете `middlewares/`; в `api/` и `utils/` их нет.

**Сущности и схемы**
- Доменные сущности наследуют `Entity` (UUID `id`) и при необходимости `TimestampMixin`. В `core/entities` также
  живут доменные `StrEnum` и функции доменной валидации (например, нормализация тегов в `core/entities/tag.py`).
- Все pydantic-схемы наследуют `core.schemas.BaseSchema` (`from_attributes`, `arbitrary_types_allowed`), не голый
  `BaseModel`. В корне `core/schemas/` — только `__init__.py` и `baseschema.py`: в нём `BaseSchema`, общие
  аннотированные типы (`Money`, `PositiveMoney`, `Rate`) и их константы точности. Отдельные модули под общие типы
  в корне `core/schemas/` (`money.py`, `rate.py` и т. п.) не заводятся.
- `core/schemas/api/<resource>.py` — только DTO API: тела и query-параметры запросов, ответы, `Page`/`PageParams`,
  переиспользуемые типы полей и валидаторы входа (`fields.py`). Схемы запроса и ответа разделены; сущности наружу
  не отдаются напрямую. Импорт снаружи пакета — только `from core.schemas.api import ...`.
- `core/schemas/projections/<resource>.py` — только внутренние схемы: возвраты и аргументы репозиториев, утилит
  и сервисов, которые не являются сущностями и не уходят в HTTP как есть (записи выборок, агрегаты, фильтры,
  результаты распознавания, контексты). Импорт снаружи — только `from core.schemas import ...`.
- Внутри пакета `core/schemas` — относительные импорты; `from core.schemas.<module> import ...`,
  `from core.schemas.api.<module> import ...` и `from core.schemas.projections import ...` снаружи запрещены.
  Сущности так же импортируются только из пакета: `from core.entities import ...`.
- Вне `core/schemas` не объявляются `@dataclass`, `NamedTuple` и `BaseModel` для передачи данных между слоями:
  в `core/protocols`, `core/services`, `repositories`, `utils` и `api` таких классов нет. Исключение — приватные
  изменяемые аккумуляторы внутри одного модуля и опции конфигурации инфраструктурных адаптеров в `utils`.
  Бывший `frozen` dataclass становится схемой с `model_config = ConfigDict(frozen=True)`; создаётся только
  именованными аргументами.
- У каждой Pydantic-модели backend (сущности `core/entities`, схемы `core/schemas` и `core/schemas/api`, `Settings`,
  модели в `utils`) — русский docstring класса, у каждого поля — `Field(description=...)` с русским описанием.
  Покрытие 100%, описания попадают в OpenAPI. Проверяется `test_model_descriptions`
  в `tests/unit/test_architecture.py`.

**Ошибки**
- Бизнес-ошибки — исключения от `AppError` (`core/exceptions`), у каждого свой `status_code`: 400 `ClientError`,
  401 `AuthenticationError`, 403 `PermissionDeniedError`, 404 `NotFoundError`, 409 `AlreadyExistsError`. Новые ошибки
  добавляются в `core/exceptions/` и экспортируются в `__init__.py`.
- Все ошибки отдаются как JSON `{"detail": ...}`; обработчики зарегистрированы в `api/errors.py`, в роутерах ошибки не
  перехватываются. Ошибки валидации запроса возвращаются с кодом 400 (`detail` — список, всегда сериализуемый).
- Необработанное исключение превращает `UnhandledErrorMiddleware` в `500 {"detail": "Internal server error"}` (с логом и
  Sentry). Он стоит **внутри** CORS, поэтому ответ 500 получает CORS-заголовки, и frontend видит статус и показывает toast.
  Не заменяй его на `@app.exception_handler(Exception)`: такой ответ остаётся без CORS-заголовков.
- Приложение собирается в `main.create_app()`; порядок middleware важен (последний добавленный — самый внешний).

**Время и идентификаторы**
- Время и UUID берутся напрямую из стандартной библиотеки: `datetime.now(UTC)` в сервисах, `uuid4()`.
  `Entity.id` — `default_factory=uuid4`, `TimestampMixin.created_at` — `default_factory` с `datetime.now(UTC)`.
  Протоколы-обёртки (`Clock`, `IdGenerator`) и их реализации в `utils/` запрещены. Часовой пояс операций —
  константа `OPERATION_TIMEZONE` в `core.entities`; «сейчас» в нём — `datetime.now(OPERATION_TIMEZONE)`.
- Тесты не подменяют часы: проверяют свойства времени (тип, порядок, интервал), а где важно точное значение —
  сервис принимает момент явным аргументом сценария.

**Пагинация**
- Запрос: `Annotated[PageParams, Query()]` (`limit` 1..100, по умолчанию 20; `offset` ≥ 0). Ответ: `Page[T]`
  (`items`, `total`, `limit`, `offset`) из `core.schemas.api`.

**CORS**
- Разрешённые origin — `CORS_ORIGINS` (через запятую, формат `scheme://host[:port]`, `*` запрещён); пустое значение
  выключает CORS. Подключается `middlewares/configure_cors.py` с `allow_credentials=True`.

**База данных**
- Таблицы определяются в `models/` на общем `utils.basemodel.metadata`; новые модели импортируются в
  `models/__init__.py`, иначе Alembic их не увидит.
- `utils.database.get_session` выполняет commit при успешном выходе из зависимости, rollback при исключении.
  Для `SessionDep` выход происходит после отправки ответа, для `FunctionSessionDep` (`scope="function"`) — до неё.
  Репозитории и сервисы сами не коммитят.
- Любое изменение схемы БД — миграция Alembic (`make be-makemigrations msg="..."`, `make be-migrate`).
  Миграции ревьюятся вручную.
- Данные пользователей изолированы: каждый запрос к пользовательским данным фильтруется по владельцу.

**Настройки**
- Все параметры окружения — поля `Settings` в `settings.py` с `alias`. Пример значений — `backend/.env.example`.
  Секреты не коммитятся (`.env` в `.gitignore`).

**Иконки**
- Iconpack — [Lucide](https://lucide.dev). Иконка категории и кошелька хранится в БД как строка — имя иконки
  Lucide в kebab-case (например `wallet`, `banknote`); frontend отрисовывает иконку по этому имени.
- Справочник допустимых имён — таблица `icons` (`id`, `name`), заполняется сидом `seeds/icons.json`. Новая иконка —
  новая строка в сиде с UUID из `uuid.uuid4()`. Список отдаёт `IconService` (`GET /api/icons`); сервисы категорий
  и кошельков проверяют имя через `IconLookupProtocol` и отвечают 400 на неизвестное имя. Списки иконок в коде
  (JSON или константы в `core`) и валидаторы имени в схемах запрещены.

**Авторизация**
- JWT (PyJWT, HS256, подпись `JWT_SECRET`): пара access + refresh; **токены на сервере не хранятся**. Время жизни задаётся в
  `.env` (по умолчанию 15 минут и 30 дней), в коде не хардкодится. `sub` — `user_id`; `token_type` различает access и refresh.
- Токены передаются только через cookies: backend сам ставит и удаляет их (`HttpOnly`, `Secure` вне development,
  `SameSite`), читает из запроса; frontend лишь отправляет запросы с `credentials`. В теле ответа токены не возвращаются.
- Refresh скользящий: каждый `/refresh` выдаёт новую пару токенов. Отзыв без хранения токенов — `token_version`
  пользователя: он лежит в claim `ver` refresh, `/refresh` сверяет его с БД; logout и смена пароля увеличивают его и
  гасят все refresh пользователя. Access проверяется без обращения к БД (после logout действует до истечения TTL).
- Вход по email (нижний регистр, уникален). Пароли — argon2id (8–128 символов), хеширование выполняется вне event loop.
  Ответ на неверные учётные данные одинаков для неизвестного email и неверного пароля.
- Регистрация включается настройкой `REGISTRATION_ENABLED`.
- Frontend и backend работают на разных origin, но обязаны быть same-site (общий registrable domain, в dev —
  `localhost` с разными портами) при `SameSite=Lax`. CORS: `allow_credentials=true` и точный список origin
  `CORS_ORIGINS` из `.env`; `*` запрещён.
- CSRF: на небезопасных методах (POST/PUT/PATCH/DELETE) проверяется заголовок `Origin` по `CORS_ORIGINS`,
  тело принимается только как JSON. Refresh-cookie ставится с `Path=/api/auth`.
- Текущий пользователь получается зависимостью из `depends/`; сервисы получают `user_id` явным аргументом.

**Сидирование**
- Справочные данные (например глобальные валюты) сидируются **не миграциями**, а при старте приложения в `lifespan`.
- Механизм — `utils/seeding.py`; данные — JSON в `src/seeds/`. Сидирование идемпотентно (upsert по явному UUID)
  и безопасно при нескольких репликах (advisory lock).
- В сидах **всегда явные UUID**, сгенерированные функцией (`uuid.uuid4()`), например
  `uv run python -c "import uuid; print(uuid.uuid4())"`. Выдуманные идентификаторы вроде `1111-…` запрещены.
  Выданный UUID не меняется никогда.
- В тестах сидирование отключается настройкой или подменой, чтобы `make test` не требовал БД.

**Деньги и валюты**
- Суммы — `Decimal`/`NUMERIC`, никогда `float`: в схемах тип `Money` (`core.schemas`, до 24 цифр, 8 знаков,
  в JSON — строка), в таблицах столбец `MONEY` (`models/types.py`, `NUMERIC(24, 8)`). Валюта суммы указывается всегда.
- У воркспейса основная валюта (`workspaces.currency_id`); у кошелька ровно одна валюта (`wallets.currency_id`),
  которая может совпадать с валютой воркспейса. Смена валюты запрещена при наличии операций,
  ручных фиксаций курса или автопополнения (409).
- Пополнение (`/topups`) использует категорию `income`: ноги в валюте воркспейса и в валюте кошелька (одна нога, если
  валюты совпадают). Курс не хранится отдельным полем и выводится из сумм ног. Ручное пополнение учитывается как доход.
- Расход (`/transactions`) — категория `expense`, одна нога в валюте кошелька; валюта в запросе не передаётся.
- Кошелёк с валютой, отличной от основной, может получить категорию автопополнения при создании. При вводе суммы
  списания в основной валюте расход и связанное пополнение записываются атомарно. Связанное пополнение редактируется
  и удаляется через расход, участвует в курсе и исключается из денежных доходов.
- Переводы между кошельками и учёт остатков не входят в предметную область.
- Кошелёк можно подключить к нескольким воркспейсам одного владельца с одинаковой основной валютой.
  Расходы и денежные доходы относятся к конкретному воркспейсу. Для расчёта курса доступны общие пополнения.
- В сводке аналитики обязательна группировка `group_by` (кошелёк, категория, валюта или день).
  Границы периода необязательны. По умолчанию суммы показаны в валюте воркспейса, через `display_currency`
  можно выбрать и валюту подключённого кошелька. Для пересчёта используется простое среднее курсов
  по пополнениям подключённых кошельков за выбранный период. Средний курс отдельного кошелька
  рассчитывается только по его пополнениям.
- Удаление физическое; связанные данные защищаются внешними ключами (запрет или каскад — решается в OpenSpec-изменении).
- Категория может ссылаться на родителя того же типа в своём воркспейсе. Список API остаётся постраничным и содержит
  `parent_id`. Циклы запрещены. Родителя с детьми и категорию, выбранную для автопополнения, нельзя удалить или
  перевести в другой тип (409). Тип категории расхода, у которого есть связанное пополнение, также защищён (409).

**Тесты**
- `tests/` зеркалит `src/`. Unit-тесты не требуют БД и внешних сервисов (зависимости подменяются fake-реализациями
  из `tests/fakes/`). Модуль fake-реализаций называется по модулю протокола без суффикса `_protocol`
  (`s3_protocol.py` → `tests/fakes/s3.py`) и содержит fake для всех протоколов этого модуля.
- `tests/unit/` повторяет пути `src/`: тесты модуля `core/services/wallet_service.py` лежат только в
  `tests/unit/core/services/test_wallet_service.py`, тесты `settings.py` — в `tests/unit/test_settings.py`.
  Исключения — тесты самой тестовой инфраструктуры (`test_architecture.py`, `test_testing_settings.py`).
  В каждом каталоге тестов есть `__init__.py`, поэтому одноимённые модули в `unit/`, `api/`, `smoke/`
  и `infrastructure/` не конфликтуют.
- `tests/unit/test_architecture.py` проверяет слои, импорт через пакеты, нейминг сервисов, репозиториев и протоколов,
  расположение схем, создание сервисов и репозиториев в `depends/`, SQL только в `repositories` и `models` и узость протоколов: сервис или стратегия вызывает все
  методы протокола, от которого зависит (зависимость, переданная дальше целиком, не проверяется). Новое структурное правило из этого skill сопровождается проверкой в архитектурном тесте.
- `tests/smoke/` — smoke-тесты с `pytestmark = pytest.mark.smoke`: приложение поднимается, критичные эндпоинты отвечают.
- Тесты с БД лежат **только** в `tests/infrastructure/`: каталог получает маркер `infrastructure` автоматически,
  фикстуры БД (`engine`, `db_session` с откатом транзакции) определены только там. `make test` и голый `pytest`
  (`addopts = -m "not infrastructure"`) их не запускают; они идут через `make test-infra`. Внешние сервисы и секреты — то же правило.
- Тесты работают с отдельной БД `TEST_POSTGRES_DB` (по умолчанию `app_test`, имя обязано оканчиваться на `_test`;
  `TEST_POSTGRES_HOST`/`TEST_POSTGRES_PORT` при запуске с хоста). `conftest.py` подменяет `POSTGRES_*` до импорта
  `settings`, так что БД разработки тесты не затрагивают. Схема создаётся `alembic upgrade head`.
- CI ([backend.yml](../../../.github/workflows/backend.yml), job `test`: `make lint`, `make test`) идёт **без БД** —
  не добавляй в unit/smoke скрытых зависимостей от БД. `make test-infra` в CI не запускается.
- `asyncio_mode = "auto"`: асинхронные тесты не требуют декоратора.
