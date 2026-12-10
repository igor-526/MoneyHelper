# Интеграция S3-хранилища и вложений к операциям

## Why

Пользователю нужно прикреплять к расходам и пополнениям подтверждающие документы и фотографии (чеки, квитанции, PDF, таблицы, текстовые файлы), просматривать фотографии прямо в интерфейсе и открывать остальные документы по прямой ссылке в браузере. Кроме того, при ИИ-распознавании чеков текущая передача фотографий в base64 внутри JSON и хранение бинарных данных в PostgreSQL (`expense_preview_job_inputs.images`) перегружает HTTP-запросы и базу данных и не позволяет автоматически сохранять фото чека как вложение к созданным расходам.

## What Changes

- Развёртывание локального S3-совместимого хранилища MinIO (с постоянным томом, healthcheck и автоинициализацией бакета с политикой публичного чтения `download`) в `.docker-compose/docker-compose.infra.yml` и универсальная конфигурация S3 в `backend/src/settings.py`, совместимая с MinIO и Selectel Object Storage.
- Добавление эндпоинта немедленной загрузки файлов `POST /api/workspaces/{workspace_id}/files` (`multipart/form-data`) с сохранением объекта в S3 и метаданных в БД (`files`), валидацией неисполняемых файлов (расширения, MIME, сигнатуры, размер), детерминированным подбором уникального имени с постфиксом-счётчиком в рамках воркспейса (с защитой от гонок) и выдачей прямой публичной ссылки.
- Поддержка вложений (`file_ids` на входе, `files` на выходе) в операциях расходов (`transactions`) и ручных пополнений (`topups`) через связь many-to-many (`transaction_files`). Открепление файла и удаление операции/задания удаляют только строки связей в БД; записи `files` и объекты S3 в рамках этой задачи физически не удаляются.
- Перевод ИИ-распознавания чеков на немедленную загрузку фотографий в S3 при выборе: `POST /api/workspaces/{workspace_id}/transactions/ai/preview` принимает `file_ids` (1..3 UUID) вместо base64 `images`, бинарные столбцы удаляются из `expense_preview_job_inputs`, воркер Celery скачивает фото по одному из S3 перед отправкой в LLM, а при подтверждении задания (`POST .../jobs/{job_id}/confirm`) все файлы задания автоматически прикрепляются ко всем созданным расходам.
- Обновление `FetchApiClient` / `FakeApiClient` для поддержки `FormData` без принудительного `application/json`, добавление блока немедленной загрузки и управления вложениями в `TransactionForm`, `TopupForm` и `ReceiptPhotos`, встроенного просмотрщика фотографий (`Image.PreviewGroup`), открытия документов в новой вкладке браузера и компактного индикатора/доступа к вложениям в `TransactionCard`.

## Capabilities

### New Capabilities

- `file-attachments` — загрузка, валидация, именование с защитой от гонок и хранение вложений в S3-совместимом хранилище с выдачей прямых публичных URL.

### Modified Capabilities

- `transactions` — прикрепление/открепление файлов к расходам (`file_ids` / `files`), перевод ИИ-распознавания на `file_ids` и S3 (с учётом готовности S3 в `capability`), автоматическое прикрепление файлов задания к созданным расходам при подтверждении.
- `topups` — прикрепление/открепление файлов к ручным пополнениям (`file_ids` / `files`), сохранение запрета редактирования вложений напрямую на связанном автопополнении.
- `csrf-protection` — разрешение `multipart/form-data` для эндпоинта загрузки файлов при сохранении обязательной проверки заголовка `Origin` для всех небезопасных HTTP-методов.
- `api-client` — поддержка передачи `FormData` в `FetchApiClient` и `FakeApiClient` без принудительной сериализации JSON и заголовка `Content-Type: application/json`.
- `frontend-transactions` — блок немедленной загрузки и управления вложениями в формах расхода и пополнения, встроенный просмотрщик фотографий и открытие документов в новой вкладке, индикатор и просмотр вложений в `TransactionCard`, перевод ИИ-распознавания на немедленную загрузку в S3 и отправку `file_ids`.

## Impact

- **API (затронутые и новые маршруты):**
  - Новый: `POST /api/workspaces/{workspace_id}/files` (`multipart/form-data` -> `201 Created`).
  - Изменённые контракты:
    - `POST/PUT/GET /api/workspaces/{workspace_id}/transactions` и `GET /api/workspaces/{workspace_id}/transactions/{transaction_id}` — добавлены `file_ids` (вход, опционально) и `files` (выход).
    - `POST/PUT/GET /api/workspaces/{workspace_id}/topups` и `GET /api/workspaces/{workspace_id}/topups/{topup_id}` — добавлены `file_ids` (вход, опционально) и `files` (выход).
    - `GET /api/workspaces/{workspace_id}/transactions/ai/capability` — учитывает и ключ ИИ, и настроенность S3.
    - `POST /api/workspaces/{workspace_id}/transactions/ai/preview` — принимает JSON с `file_ids: list[UUID]` вместо base64 `images` (ломающее изменение контракта между backend и frontend, обновляются согласованно).
    - `POST /api/workspaces/{workspace_id}/transactions/ai/jobs/{job_id}/confirm` — автоматически прикрепляет файлы задания ко всем созданным расходам.
- **БД и миграция Alembic (обязательна):**
  - Новая миграция `20261210_0022_s3_file_attachments` (от `20261209_0021`):
    - создаёт таблицы `files`, `transaction_files`, `expense_preview_job_files`;
    - удаляет бинарные столбцы `images` и `media_types` из `expense_preview_job_inputs` (только схема, без прикладного изменения данных; незавершённые задания без записей в `expense_preview_job_files` переводятся в `failed` (`interrupted`) штатным runtime-механизмом `start`/`recover`).
- **Инфраструктура и зависимости:**
  - `.docker-compose/docker-compose.infra.yml` и `.docker-compose/.env.example` — сервисы `minio` и `minio-init`, том `moneyhelper_minio_data`.
  - `backend/pyproject.toml` и `backend/uv.lock` — добавляются зависимости `boto3` и `python-multipart` (в `dev` — `boto3-stubs[s3]`).
  - `backend/.env.example` и `backend/src/settings.py` — новые переменные `S3_*` и `FILE_MAX_BYTES`.
  - Helm-чарты (`backend/.helm/`) не требуют изменений: переменные окружения backend и воркеров уже подтягиваются из `secretName`.

## Вне рамок

- Фоновый воркер очистки неиспользуемых записей `files` и объектов в S3 (вынесено в следующую отдельную задачу).
- Подписанные приватные URL (presigned URLs) и проксирование выдачи файлов через backend (используются прямые публичные ссылки бакета).
- Редактирование метаданных, переименование уже загруженных файлов, отдельные папки или общая галерея файлов вне операций.
- Изменение логики аналитики, расчёта курсов валют, переводов и общих кошельков.
- Изменение Helm-чартов и Kubernetes-манифестов.
