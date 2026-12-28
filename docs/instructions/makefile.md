# Makefile: команды

Запуск — из корня репозитория. Всё приложение — один Compose-проект `moneyhelper` (файлы `.docker-compose/`).
Порядок QualityGate и требования к проверкам — [agents/quality_gate.md](../../agents/quality_gate.md).

## Инфраструктура и backend

| Команда | Назначение |
|---|---|
| `make network` | создать общую сеть `moneyhelper_network` (вызывается целями запуска) |
| `make infra` | поднять PostgreSQL, Redis и MinIO |
| `make be-build` / `make be` | собрать и запустить backend |
| `make be-build-nc` | собрать образ backend без кэша |
| `make be-attach` | запустить backend без отсоединения от терминала |
| `make be-makemigrations msg="..."` | создать миграцию |
| `make be-migrate` | применить миграции из запущенного контейнера backend |
| `make be-down` / `make infra-down` / `make fe-docker-down` | остановить backend / инфраструктуру / контейнер frontend (тома сохраняются) |
| `make down` | остановить всё |
| `make ps` | контейнеры проекта `moneyhelper` |

## QualityGate

| Команда | Назначение |
|---|---|
| `make format` / `make lint` / `make test` | обязательная последовательность QualityGate для изменений приложения |
| `make quality` | автоматические проверки QualityGate: `format` → `lint` → `test` одной командой |
| `make test-unit` | только unit-тесты |
| `make test-smoke` | только smoke-тесты (приложение поднимается, критичные эндпоинты отвечают в тестовом окружении pytest) |
| `make test-infra` | тесты с маркером `infrastructure` (лежат в `backend/tests/infrastructure/`, нужна БД: `make infra`) |
| `make check-version` | сверка версий выпуска (входит в `make lint`) |

## Frontend

| Команда | Назначение |
|---|---|
| `make fe-install` | установить зависимости frontend (`npm ci`; остальные `fe-*` делают это сами при необходимости) |
| `make fe-dev` | dev-сервер frontend на `http://localhost:5173` |
| `make fe-build` / `make fe-preview` | сборка frontend (`tsc` + `vite build`) / сборка и предпросмотр (так проверяется PWA) |
| `make fe-test` / `make fe-lint` / `make fe-format` | QualityGate только для frontend |
| `make fe-pwa-assets` | перегенерировать PWA-иконки из `frontend/public/icon.svg` |
| `make fe-docker-build` / `make fe-docker` | собрать и запустить контейнер frontend (nginx + production-сборка) |
| `make fe-docker-build-nc` | собрать образ frontend без кэша |
