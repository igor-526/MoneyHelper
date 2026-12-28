# Тесты backend

## Тесты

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
