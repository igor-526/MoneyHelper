## Why

21 декабря 2026 worker распознавания был убит ядром (`oom_kill`) на фото 3072×4096: подготовка изображения в `backend/src/clients/ai.py` декодирует кадр в Pillow и поднимает пик памяти, а при `--concurrency=3` запаса контейнера 512 Mi не хватает. Нужно передавать модели ссылку на файл, не ограничивая разрешение пользовательских фото и не поднимая лимит памяти.

## What Changes

- Для файлов с типом из `AI_PREVIEW_IMAGE_CONTENT_TYPES` режим `url` передаёт модели предподписанную ссылку на чтение. Worker на этом пути не скачивает объект из S3 и не вызывает Pillow.
- Режим `inline` сохраняет текущую подготовку JPEG, но вызывает `thumbnail` с `reducing_gap=2.0`. Порог рабочего разрешения остаётся не ниже 12 Мпикс.
- Настройка окружения `AI_EXPENSE_IMAGE_MODE` выбирает `url` или `inline`. Локальная разработка с MinIO использует `inline`: адреса `http://localhost:9000` и `http://minio:9000` недоступны провайдеру модели из интернета. Боевой контур с публичным Selectel включает `url`.
- Срок жизни предподписанной ссылки покрывает `AI_EXPENSE_TIMEOUT`. Каждый запрос к модели, включая повтор, получает новую ссылку. Подпись ссылки не попадает в журналы.
- Worker запускается с `--concurrency=2` и `--max-tasks-per-child=20` в Compose и Helm. Таймауты Celery и `AI_EXPENSE_TIMEOUT` не меняются: при двух параллельных заданиях они остаются согласованными.
- Контракт HTTP API, frontend и схема БД не меняются. Миграция Alembic не нужна.

## Capabilities

### New Capabilities

- Нет.

### Modified Capabilities

- `transactions`: worker в режиме `url` передаёт модели предподписанную ссылку и не скачивает файл; режим `inline` сохраняет скачивание и подготовку изображения; один worker обрабатывает до двух заданий одновременно.

## Impact

- Backend: `backend/src/clients/ai.py`, `backend/src/core/services/receipt_recognition_service.py`, узкий протокол S3 в `backend/src/core/protocols/utils/s3_protocol.py`, адаптер `backend/src/utils/s3.py`, сборка в `backend/src/depends/`, поле `Settings` с alias, `backend/.env.example`.
- Запуск worker: `.docker-compose/docker-compose.be.yml`, `backend/.helm/values.yaml`, инфраструктурный тест `backend/tests/infrastructure/test_expense_preview_jobs.py`.
- API: контракт `POST /api/workspaces/{workspace_id}/transactions/ai/preview` и остальных эндпоинтов заданий не меняется. Коды ответов, изоляция данных и форма результата остаются прежними.
- Frontend: не затрагивается.
- БД: схема не меняется, миграция Alembic не нужна.
- Документация исполнителя: `docs/tasks/051_ai_expense_preview_jobs.md`, `docs/instructions/deploy.md`, `docs/instructions/backend.md`, `backend/.env.example`, раздел «Не выпущено» в `CHANGELOG.md` — только заметное пользователю.

## Вне рамок

Увеличение лимита памяти контейнера, ограничение разрешения пользовательских фото, замена Pillow, сжатие изображения в браузере, смена публичных ссылок вложений в пользовательском API, закрытие публичного чтения бакета, smoke-тест при неизменном контракте эндпоинтов.
