# План реализации: Интеграция S3-хранилища и вложений к операциям

## 1. Инфраструктура и настройки S3

- [x] 1.1. Добавить сервисы `minio` (с постоянным томом `moneyhelper_minio_data`, healthcheck и пробросом портов) и `minio-init` (автоматическое идемпотентное создание бакета и политика `download`) в `.docker-compose/docker-compose.infra.yml`.
- [x] 1.1.1. Обеспечить воспроизводимую сборку MinIO и `mc` из закреплённых официальных исходников при недоступности готовых образов; исключить `.env` из контекста сборки.
- [x] 1.2. Задокументировать переменные MinIO в `.docker-compose/.env.example` и добавить локальные значения в `.docker-compose/.env`.
- [x] 1.3. Добавить настройки S3 (`S3_ENDPOINT_URL`, `S3_REGION`, `S3_BUCKET`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`, `S3_PUBLIC_BASE_URL`, `S3_KEY_PREFIX`, `S3_ADDRESSING_STYLE`, `FILE_MAX_BYTES`), их валидацию и свойство `s3_configured` в `backend/src/settings.py`; обновить `backend/.env.example` (с комментариями для MinIO и Selectel) и локальный `backend/.env`.
- [x] 1.4. Добавить зависимость `boto3` и `python-multipart` (если отсутствует) в `backend/pyproject.toml` и обновить `backend/uv.lock` (`boto3-stubs[s3]` в `dev` для mypy при необходимости).

## 2. Backend: домен, валидация, S3-адаптер и загрузка файлов

- [x] 2.1. Создать доменные сущности `StoredFile`, `FileAttachment` и константы типов изображений в `backend/src/core/entities/file.py`; добавить поле `files: tuple[FileAttachment, ...] = ()` в `Transaction` (`backend/src/core/entities/transaction.py`).
- [x] 2.2. Добавить исключения `FileTooLargeError` (413), `StorageOperationError` (502), `StorageUnavailableError` (503) в `backend/src/core/exceptions/file.py` и экспортировать их в `core/exceptions/__init__.py`.
- [x] 2.3. Описать узкие протоколы `ObjectStorage`, `FileUrlBuilder`, `FileWriter`, `FileReader`, `TransactionFileRepository` в `backend/src/core/protocols/file.py` и экспортировать в `core/protocols/__init__.py`.
- [x] 2.4. Реализовать модуль валидации и санитизации файлов `backend/src/core/services/file_validation.py` (размер, безопасное имя, белый/чёрный список расширений, проверка сигнатур PE/ELF/Mach-O/shebang/HTML/SVG/PHP и валидация изображений через Pillow с извлечением размеров и `is_animated`).
- [x] 2.5. Реализовать `FileService` (`backend/src/core/services/file.py`) с генерацией уникального имени с постфиксом-счётчиком, защитой от гонок (`try_create` + повтор), загрузкой в `ObjectStorage` и формированием `FileAttachment` с публичным `url`.
- [x] 2.6. Реализовать `S3ObjectStorage` и `PublicFileUrlBuilder` в `backend/src/utils/s3_storage.py` (на `boto3` + `asyncio.to_thread`, поддержка `path`/`virtual`/`auto`, настройка для MinIO и Selectel).
- [x] 2.7. Создать SQLAlchemy Core таблицы `files` и `transaction_files` в `backend/src/models/file.py`, таблицу `expense_preview_job_files` и обновить `expense_preview_job_inputs` (удалить `images` и `media_types`) в `backend/src/models/expense_preview_job.py`; экспортировать в `backend/src/models/__init__.py`.
- [x] 2.8. Реализовать `FileRepository` и `TransactionFileRepository` в `backend/src/repositories/file.py`.
- [x] 2.9. Добавить API-схему `FileAttachmentOut` (`backend/src/api/schemas/file.py`), роутер `POST /api/workspaces/{workspace_id}/files` (`backend/src/api/files.py`), зависимости (`backend/src/depends/file.py`) и подключить роутер в `backend/src/main.py`.

## 3. Backend: интеграция с операциями, ИИ-распознаванием и миграция

- [x] 3.1. Обновить `TransactionService` и `TopupService`, схемы `TransactionCreate`/`TransactionOut`/`TopupCreate`/`TopupOut`, роутеры `transactions.py`/`topups.py` и `depends/`: проверка принадлежности `file_ids` воркспейсу (`404`), сохранение/замена связей в `transaction_files`, загрузка `files` в ответах операций, отсутствие физического удаления из `files`/S3.
- [x] 3.2. Перевести ИИ-распознавание на `file_ids` и S3: обновить `api/expense_preview.py`, `api/schemas/expense_preview.py`, удалить неиспользуемый разбор base64 из `api/expense_preview_input.py`, обновить `core/schemas/expense_preview_job.py`, `core/services/expense_preview_job.py`, `repositories/expense_preview_job.py`, `depends/expense_preview.py` (включая `is_expense_preview_enabled` с проверкой `s3_configured`).
- [x] 3.3. Обновить Celery-воркер (`backend/src/utils/expense_preview_tasks.py`): скачивание фотографий из S3 через `ObjectStorage` по одной перед отправкой в LLM; обновить `ExpensePreviewConfirmationService.confirm` для автоматического прикрепления всех файлов задания ко всем созданным расходам.
- [x] 3.4. Создать и проверить миграцию Alembic `20261210_0022_s3_file_attachments.py` (`upgrade` и `downgrade`).
- [x] 3.5. Написать backend unit-тесты (`file_validation`, `FileService`, `TransactionService`/`TopupService` с вложениями, `ExpensePreviewJobService`/`confirm`/`recognize_preview`), smoke-тесты (`POST /files`, операции с вложениями, ИИ-превью с `file_ids`) и инфраструктурные тесты БД (`tests/infrastructure/`).

## 4. Frontend: API-клиент, загрузка файлов, формы операций и ИИ-чек

- [x] 4.1. Обновить `FetchApiClient` и `FakeApiClient` для поддержки `FormData` без `Content-Type: application/json` и `JSON.stringify`; добавить unit-тест в `FetchApiClient.test.ts`.
- [x] 4.2. Добавить необходимые иконки Lucide (`paperclip`, `file-text`, `external-link`, `upload`, `x` — недостающие) в `frontend/src/shared/ui/icons.ts` и синхронизировать `backend/src/core/icons.json` (если требуется тестом синхронизации — проверить `icons.sync.test.ts`).
- [x] 4.3. Создать модуль `frontend/src/features/files/`: `FileAttachment.ts`, `useUploadFile.ts`, `FileAttachmentsField.tsx` (немедленная загрузка при выборе, индикатор, превью фото в `Image.PreviewGroup`, документы со ссылкой `target="_blank" rel="noopener noreferrer"`, открепление без DELETE), `FileAttachmentsViewer.tsx` (просмотр вложений из карточки).
- [x] 4.4. Обновить `Transaction.ts`, `TransactionForm.tsx`, `TopupForm.tsx` и `TransactionCard.tsx`: поддержка `files` / `file_ids`, блокировка отправки во время загрузки, компактный индикатор вложений и быстрый просмотр из карточки.
- [x] 4.5. Обновить `ExpenseDraftProvider.tsx`, `ReceiptPhotos.tsx`, `aiExpenseApi.ts`, `AiExpenseImport.tsx`: немедленная загрузка фото чеков через `/files`, хранение `FileAttachment` в черновике, отправка `file_ids` в `/transactions/ai/preview`, удаление `readPhoto` (base64).
- [x] 4.6. Написать и обновить frontend-тесты (`FetchApiClient.test.ts`, `FileAttachmentsField.test.tsx`, `TransactionForm.test.tsx`, `TopupForm.test.tsx`, `TransactionCard.test.tsx`, `TransactionsPage.test.tsx`).

## 5. Документация и QualityGate

- [x] 5.0. По независимому ревью исправить гонку имени/ключа S3, импорт dev-зависимости в production, потерю загрузки ИИ-чека при закрытии формы и обход лимита multipart до авторизации; добавить регрессионные тесты.

- [x] 5.1. Обновить раздел «Не выпущено» в `CHANGELOG.md` кратким описанием изменений с точки зрения пользователя.
- [x] 5.2. Провести QualityGate отдельным субагентом: `make format`, `make lint`, `make test`, `make test-infra`, запуск MinIO (`make infra`), пересборка и обновление контейнеров (`make be-build`, `make fe-docker-build`, применение миграции `alembic upgrade head`, `make be`, `make fe-docker`), проверка ревизии Alembic, smoke-проверки API и проверка пользовательских сценариев в браузере (с минимальным использованием LLM для экономии ДС).
