# Архитектура backend

Python 3.14, FastAPI, SQLAlchemy Core + asyncpg, PostgreSQL, Alembic, uv, pytest, ruff, flake8, mypy.
Архитектура приложения следует Clean Architecture.

## Структура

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
├── pyproject.toml         # зависимости и конфигурация ruff/pytest/mypy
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

## SOLID (обязателен)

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

## Как добавлять фичу

1. `core/entities` — сущность и инварианты.
2. `core/protocols/<вид>/*_protocol.py` — узкие протоколы репозиториев и внешних зависимостей.
3. `core/services/<name>_service.py` — сценарий; тест на fake-репозиториях.
4. `models` + миграция Alembic; `repositories/<resource>_repository.py` — реализация протокола.
5. `core/schemas/api` и `api` — контракт и роутер; фабрики в `depends/repositories.py` и `depends/services.py`.
6. unit-тесты, smoke-тест эндпоинта, QualityGate.

Нарушения, на которых ревью останавливается, перечислены в
[чеклисте ревью](#чеклист-ревью).

## Слои и ответственность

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

## Чеклист ревью

**Что считается нарушением (ревью останавливает):** SQL или `select()` вне `repositories` и определений схемы в `models`; импорт `fastapi`,
`sqlalchemy`, `settings` внутри `core`; бизнес-логика в роутере; сервис, сам создающий свой репозиторий;
`isinstance`/`if type ==` для ветвления по видам вместо полиморфизма; протокол с методами, которые потребитель
не использует; класс протокола без суффикса `Protocol` или файл протокола без суффикса `_protocol.py`; протокол вне
`core/protocols/<вид>/` (в том числе в `depends/`, `utils/` или рядом с реализацией); протокол над сервисом
из `core/services`; модуль в `core/services` без класса `*Service` (модуль-помойка с функциями); публичная функция
уровня модуля в `core/services`; модуль в `utils/`, оборачивающий стандартную библиотеку (часы, генератор UUID);
импорт в обход `__init__.py` пакета.

Для backend сверяй с `tests/unit/test_architecture.py`: он ловит SQL вне `repositories` и `models`, нарушения слоёв и импортов
и протоколы с неиспользуемыми методами. Вручную проверь ответственность роутеров и сервисов, отсутствие лишних
абстракций, создание сервисов только в `depends/services.py`, зависимости, переданные дальше целиком (их
архитектурный тест не разбирает), подстановку fake-реализаций и изоляцию данных по владельцу.
