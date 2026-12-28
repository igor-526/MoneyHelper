# Контракт HTTP API

## Сущности и схемы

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

## Ошибки

- Бизнес-ошибки — исключения от `AppError` (`core/exceptions`), у каждого свой `status_code`: 400 `ClientError`,
  401 `AuthenticationError`, 403 `PermissionDeniedError`, 404 `NotFoundError`, 409 `AlreadyExistsError`. Новые ошибки
  добавляются в `core/exceptions/` и экспортируются в `__init__.py`.
- Все ошибки отдаются как JSON `{"detail": ...}`; обработчики зарегистрированы в `api/errors.py`, в роутерах ошибки не
  перехватываются. Ошибки валидации запроса возвращаются с кодом 400 (`detail` — список, всегда сериализуемый).
- Необработанное исключение превращает `UnhandledErrorMiddleware` в `500 {"detail": "Internal server error"}` (с логом и
  Sentry). Он стоит **внутри** CORS, поэтому ответ 500 получает CORS-заголовки, и frontend видит статус и показывает toast.
  Не заменяй его на `@app.exception_handler(Exception)`: такой ответ остаётся без CORS-заголовков.
- Приложение собирается в `main.create_app()`; порядок middleware важен (последний добавленный — самый внешний).

## Пагинация

- Запрос: `Annotated[PageParams, Query()]` (`limit` 1..100, по умолчанию 20; `offset` ≥ 0). Ответ: `Page[T]`
  (`items`, `total`, `limit`, `offset`) из `core.schemas.api`.

## CORS

- Разрешённые origin — `CORS_ORIGINS` (через запятую, формат `scheme://host[:port]`, `*` запрещён); пустое значение
  выключает CORS. Подключается `middlewares/configure_cors.py` с `allow_credentials=True`.

## Авторизация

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
