---
name: smoke
description: Сборка и проверка MoneyHelper на запущенном приложении по профилю QualityGate после автоматических тестов.
---

# Проверка на запущенном приложении

Примени охват из [профиля QualityGate](../../../agents/quality_gate.md#профили). Команды выполняй из корня по
инструкциям [Makefile](../../../docs/instructions/makefile.md), [backend](../../../docs/instructions/backend.md) и
[frontend](../../../docs/instructions/frontend.md).

1. Используй доступное окружение проверки с настроенными `backend/.env`, `frontend/.env` и `.docker-compose/.env`.
   Если инфраструктура ещё не запущена, выполни `make infra`. При обновлении сохрани контейнер PostgreSQL и его том.
2. Собери backend через `make be-build`, frontend через `make fe-docker-build` в пределах выбранного профиля.
   Для QG-FULL собери оба образа. Если проверка затрагивает PWA, проверь production-сборку: контейнер frontend
   или `make fe-preview` для локального предпросмотра.
3. Если есть новые миграции, примени их до запуска нового backend. В Compose для этого можно запустить
   `docker compose -f .docker-compose/docker-compose.be.yml --env-file backend/.env run --rm backend-migration`
   с включёнными миграциями (`SKIP_MIGRATIONS` не должен быть `true`). Убедись, что команда завершилась успешно.
4. Обнови затронутые сервисы через `make be` и/или `make fe-docker`. Проверь контейнеры командой `make ps`.
   На backend проверь доступность `GET /health` по порту `EXPOSE_APP_PORT`, а для миграции сверь текущую ревизию
   и head командой `docker exec moneyhelper-backend sh -c 'cd src && uv run --no-sync alembic current && uv run --no-sync alembic heads'`.
   Для frontend проверь загрузку по `EXPOSE_FE_PORT` и применимые запросы к API.
5. Проверь затронутые сценарии HTTP-запросами к работающему API и/или действиями в браузере. Используй сценарии и
   ожидаемые результаты из OpenSpec и критериев приёмки. `make test-smoke` запускает pytest и входит в покрытие
   `make test`. Самостоятельная проверка работающих сервисов использует их реальные адреса.

В отчёте укажи команды, сценарии, результаты и причины пропуска неприменимых проверок.
