# Дизайн интеграции S3-хранилища и вложений к операциям

## 1. Обзор и принципы архитектуры

Архитектура строго следует слоям и принципам SOLID из `AGENTS.md`:
- Направление зависимостей: `api → depends → core ← repositories` и `core ← utils` (реализации адаптеров).
- `core` не импортирует `boto3`, `fastapi`, `sqlalchemy`, `settings` и `utils`; вся работа с S3, БД, временем и UUID идёт через узкие `typing.Protocol`.
- `api` отвечает только за разбор HTTP/multipart и сериализацию схем; `core/services` — за доменные правила (валидация файлов, санитизация имени, разрешение коллизий, проверка изоляции воркспейса); `repositories` — только SQLAlchemy Core; `utils/s3_storage.py` — адаптер `boto3` поверх `asyncio.to_thread`; `depends/` — composition root.
- Физическое удаление объектов S3 и строк `files` в этой задаче не выполняется: удаляются только связи (`transaction_files`, `expense_preview_job_files`), а неиспользуемые записи `files` остаются в БД для будущего фонового воркера очистки.

Проверка файлов остаётся отдельным детерминированным модулем `file_validation`: Pillow используется
только как библиотека проверки переданных байтов, без доступа к сети, файловой системе, настройкам
или глобальному состоянию приложения. Поэтому дополнительный порт для единственного чистого
декодера в этой задаче не вводится. Вызов в рабочем потоке через `asyncio.to_thread` в `FileService`
изолирует ресурсоёмкую проверку от event loop и не меняет бизнес-правил; это ограниченное отступление
от полностью независимого от способа исполнения ядра. При появлении другого декодера или способа
исполнения этот вызов следует вынести за отдельный протокол, не меняя сценарии загрузки.

---

## 2. Инфраструктура (MinIO) и конфигурация S3

### 2.1. `.docker-compose/docker-compose.infra.yml` и `.docker-compose/.env.example`

В `.docker-compose/docker-compose.infra.yml` добавляются два сервиса в существующей сети `moneyhelper_network`:

1. `minio`:
   - Образ: `moneyhelper-minio:local`, собираемый из `.docker-compose/minio.Dockerfile`.
   - `container_name: moneyhelper-minio`, `restart: always`
   - `command: server /data --console-address ":9001"`
   - `environment`:
     - `MINIO_ROOT_USER: ${MINIO_ROOT_USER:-minioadmin}`
     - `MINIO_ROOT_PASSWORD: ${MINIO_ROOT_PASSWORD:-minioadmin}`
   - `ports`:
     - `"${EXPOSE_MINIO_PORT:-9000}:9000"`
     - `"${EXPOSE_MINIO_CONSOLE_PORT:-9001}:9001"`
   - `volumes`: `moneyhelper_minio_data:/data` (постоянный именованный том `moneyhelper_minio_data`)
   - `healthcheck`: `["CMD", "mc", "ready", "local"]`, `interval: 10s`, `timeout: 5s`, `retries: 5`
2. `minio-init` (one-shot инициализация публичного бакета):
   - Тот же локальный образ `moneyhelper-minio:local`, содержащий `mc` и оболочку.
   - `container_name: moneyhelper-minio-init`, `restart: "no"`
   - `depends_on`: `minio: { condition: service_healthy }`
   - `entrypoint: ["/bin/sh", "-c"]`
   - Команда (идемпотентная):
     ```sh
     mc alias set local http://minio:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" &&
     mc mb --ignore-existing "local/$MINIO_BUCKET" &&
     mc anonymous set download "local/$MINIO_BUCKET"
     ```
   - `environment`: `MINIO_ROOT_USER`, `MINIO_ROOT_PASSWORD`, `MINIO_BUCKET` (по умолчанию `moneyhelper`).

В `.docker-compose/.env.example` документируются:
```dotenv
MINIO_ROOT_USER=minioadmin
MINIO_ROOT_PASSWORD=minioadmin
MINIO_BUCKET=moneyhelper
EXPOSE_MINIO_PORT=9000
EXPOSE_MINIO_CONSOLE_PORT=9001
```

### 2.2. Настройки backend (`backend/src/settings.py` и `backend/.env.example`)

Готовые образы из первоначального дизайна оказались недоступны при проверке окружения.
Поэтому `make infra` воспроизводимо собирает MinIO и `mc` из официальных исходников:
MinIO `0d7408fc9969caf07de6a8c3a84f9fbb10a6739e` (тег `RELEASE.2025-04-22T22-12-26Z`),
`mc` `b00526b153a31b36767991a4f5ce2cced435ee8e` (тег `RELEASE.2025-04-16T18-13-26Z`).
Образ Go закреплён по digest, компиляция отключает CGO; runtime содержит оба бинарника,
корневые сертификаты и исходные лицензии. Локальный `.env` исключён из контекста сборки.

Добавляются поля `Settings`:
- `s3_endpoint_url: str = Field(default="", alias="S3_ENDPOINT_URL")` — URL API S3 (`http://minio:9000` локально в Docker, `https://s3.ru-1.storage.selcloud.ru` для Selectel).
- `s3_region: str = Field(default="us-east-1", alias="S3_REGION")` — регион (`us-east-1` для MinIO, `ru-1` для Selectel).
- `s3_bucket: str = Field(default="", alias="S3_BUCKET")` — имя бакета.
- `s3_access_key_id: SecretStr = Field(default=SecretStr(""), alias="S3_ACCESS_KEY_ID")`
- `s3_secret_access_key: SecretStr = Field(default=SecretStr(""), alias="S3_SECRET_ACCESS_KEY")`
- `s3_public_base_url: str = Field(default="", alias="S3_PUBLIC_BASE_URL")` — публичный базовый URL для выдачи прямых ссылок на frontend (хвостовые `/` обрезаются):
  - для локального MinIO: `http://localhost:9000/moneyhelper`;
  - для Selectel Object Storage: `https://<custom-domain>` или `https://<uuid>.selstorage.ru`.
- `s3_key_prefix: str = Field(default="", alias="S3_KEY_PREFIX")` — опциональный префикс ключей в бакете (ведущие/хвостовые `/` обрезаются; сегменты `..` и управляющие символы запрещены).
- `s3_addressing_style: Literal["path", "virtual", "auto"] = Field(default="path", alias="S3_ADDRESSING_STYLE")` — по умолчанию `"path"`, что совместимо и с MinIO, и с Selectel S3.
- `file_max_bytes: int = Field(default=10_485_760, alias="FILE_MAX_BYTES", gt=0, le=52_428_800)` — максимальный размер загружаемого файла в байтах (по умолчанию 10 МБ = 10 485 760 байт).

Правила валидации и поведения без S3:
- Пять обязательных параметров S3: `s3_endpoint_url`, `s3_bucket`, `s3_access_key_id`, `s3_secret_access_key`, `s3_public_base_url`.
- Если все пять пусты — `settings.s3_configured` равно `False`, приложение запускается корректно (в т.ч. для `make test` и окружений без S3).
- Если задана только часть из пяти параметров — `model_validator` бросает `ValueError` при старте, чтобы исключить скрытую частичную конфигурацию.
- Для непустых `s3_endpoint_url` и `s3_public_base_url` проверяется схема `http://` или `https://`, отсутствие `username`/`password`/`query`/`fragment`.
- Когда `s3_configured == False`:
  - `POST /api/workspaces/{workspace_id}/files` возвращает `503 Service Unavailable` (`StorageUnavailableError`: `{"detail": "Файловое хранилище не настроено"}`);
  - `GET /api/workspaces/{workspace_id}/transactions/ai/capability` возвращает `{"enabled": false}` (ИИ-превью требует и ключ модели, и настроенное файловое хранилище);
  - `POST /api/workspaces/{workspace_id}/transactions` и `topups` с пустым `file_ids` продолжают работать штатно.

---

## 3. Схема БД и миграция Alembic

### 3.1. Таблица `files` (`backend/src/models/file.py`)

```text
files
├── id: UUID (PK)
├── workspace_id: UUID (FK -> workspaces.id ON DELETE SET NULL, nullable=True)
├── original_filename: String(255) NOT NULL
├── stored_filename: String(255) NOT NULL
├── storage_key: String(512) NOT NULL
├── content_type: String(128) NOT NULL
├── size_bytes: BigInteger NOT NULL
├── image_width: Integer NULL
├── image_height: Integer NULL
├── is_animated: Boolean NULL
└── created_at: DateTime(timezone=True) NOT NULL
```

Ограничения и индексы:
- `UniqueConstraint("workspace_id", "stored_filename", name="uq_files_workspace_stored_filename")` — гарантирует уникальность имени файла в рамках активного воркспейса. В PostgreSQL `UNIQUE` по умолчанию трактует `NULL` как различные значения (`NULLS DISTINCT`), поэтому при удалении воркспейса (`ON DELETE SET NULL`) осиротевшие записи `files` с одинаковым `stored_filename` из разных удалённых воркспейсов не конфликтуют и сохраняют свои `storage_key` для будущего воркера очистки S3.
- `UniqueConstraint("storage_key", name="uq_files_storage_key")` — глобальная уникальность ключа в бакете.
- `CheckConstraint("size_bytes > 0", name="ck_files_size_bytes_positive")`
- `CheckConstraint("(image_width IS NULL AND image_height IS NULL) OR (image_width > 0 AND image_height > 0)", name="ck_files_image_dimensions")`
- `Index("ix_files_workspace_id", "workspace_id")`

Зачем поля `image_width`, `image_height`, `is_animated`: при загрузке изображения в `POST /files` байты уже проверяются через Pillow. Сохранение размеров и признака анимации в `files` позволяет в `POST /transactions/ai/preview` валидировать `ai_expense_max_image_pixels` и статичность изображения без повторного скачивания файла из S3 и без загрузки байтов в память HTTP-воркера.

### 3.2. Таблица `transaction_files` (`backend/src/models/file.py`)

```text
transaction_files
├── transaction_id: UUID (FK -> transactions.id ON DELETE CASCADE, NOT NULL)
├── file_id: UUID (FK -> files.id ON DELETE RESTRICT, NOT NULL)
└── position: Integer NOT NULL (server_default="0")
```

Ограничения и индексы:
- `PrimaryKeyConstraint("transaction_id", "file_id", name="pk_transaction_files")`
- `CheckConstraint("position >= 0", name="ck_transaction_files_position_non_negative")`
- `Index("ix_transaction_files_file_id", "file_id")` — для быстрой проверки неиспользуемых файлов будущим воркером очистки.

При удалении операции (`DELETE /transactions/{id}`, `DELETE /topups/{id}`, `POST /bulk/delete`, удалении кошелька/воркспейса) строки `transaction_files` удаляются каскадом, а записи `files` и объекты S3 остаются нетронутыми.

### 3.3. Таблица `expense_preview_job_files` и изменение `expense_preview_job_inputs` (`backend/src/models/expense_preview_job.py`)

Новая таблица `expense_preview_job_files`:
```text
expense_preview_job_files
├── job_id: UUID (FK -> expense_preview_jobs.id ON DELETE CASCADE, NOT NULL)
├── file_id: UUID (FK -> files.id ON DELETE RESTRICT, NOT NULL)
└── position: Integer NOT NULL
```
Ограничения и индексы:
- `PrimaryKeyConstraint("job_id", "file_id", name="pk_expense_preview_job_files")`
- `UniqueConstraint("job_id", "position", name="uq_expense_preview_job_files_position")`
- `CheckConstraint("position >= 0", name="ck_expense_preview_job_files_position_non_negative")`
- `Index("ix_expense_preview_job_files_file_id", "file_id")`

Изменение `expense_preview_job_inputs`:
- Удаляются столбцы `images` (`ARRAY(LargeBinary)`) и `media_types` (`ARRAY(String)`).
- Таблица хранит только `job_id` (PK, FK -> `expense_preview_jobs.id ON DELETE CASCADE`) и `snapshot` (`JSONB`, NOT NULL).

Жизненный цикл связей `expense_preview_job_files`:
- Создаются атомарно при `enqueue` задания.
- При `finish` со статусом `succeeded` удаляются `expense_preview_job_inputs` и `expense_preview_outbox`, но `expense_preview_job_files` **сохраняются**, чтобы `confirm` мог прикрепить все файлы задания к создаваемым расходам.
- При `confirm` (в той же транзакции после создания расходов и записи `transaction_files`) строки `expense_preview_job_files` для `job_id` удаляются, чтобы подтверждённое задание не удерживало ссылки на файлы, если пользователь позже удалит созданные расходы.
- При `finish` со статусом `failed` и при `recover` (перевод зависшего задания в `failed`) строки `expense_preview_job_files` также удаляются, т.к. ошибочное задание подтвердить невозможно.
- При `DELETE /jobs/{job_id}` строки `expense_preview_job_files` удаляются каскадом (`ON DELETE CASCADE`). Во всех случаях сами записи `files` и объекты в S3 не удаляются.

### 3.4. Миграция Alembic

Миграция `20261210_0022_s3_file_attachments.py` (`revision = "20261210_0022"`, `down_revision = "20261209_0021"`):
- `upgrade()`:
  1. Создаёт `files`, `transaction_files`, `expense_preview_job_files` со всеми ограничениями и индексами.
  2. Удаляет столбцы `images` и `media_types` из `expense_preview_job_inputs`.
  3. Не изменяет данные прикладными `UPDATE`/`DELETE`: старые незавершённые задания без связей
     `expense_preview_job_files` помечает прерванными штатный runtime-механизм `recover`, который
     очищает их outbox и входы. Такой же случай обрабатывается при попытке запуска задания;
     распознаватель не вызывается. Готовые результаты и подтверждённые операции сохраняются.
- `downgrade()`:
  1. Восстанавливает столбцы `images` и `media_types` в `expense_preview_job_inputs` с временным
     значением по умолчанию `{}`, затем убирает default. Удалённые бинарные данные не восстанавливаются;
     откат схемы не заменяет резервное копирование и требует остановки воркеров.
  2. Удаляет таблицы `expense_preview_job_files`, `transaction_files`, `files`.
- Все новые таблицы экспортируются в `backend/src/models/__init__.py`.

---

## 4. Архитектура Backend по SOLID

### 4.1. Доменные сущности (`core/entities/file.py` и `core/entities/transaction.py`)

- `IMAGE_CONTENT_TYPES = frozenset({"image/jpeg", "image/png", "image/webp", "image/gif", "image/bmp", "image/avif"})`
- `AI_PREVIEW_IMAGE_CONTENT_TYPES = frozenset({"image/jpeg", "image/png", "image/webp"})`
- `StoredFile(Entity)`:
  - `workspace_id: UUID | None`
  - `original_filename: str`
  - `stored_filename: str`
  - `storage_key: str`
  - `content_type: str`
  - `size_bytes: int`
  - `image_width: int | None = None`
  - `image_height: int | None = None`
  - `is_animated: bool | None = None`
  - `created_at: datetime`
  - `@property def is_image(self) -> bool`: `self.content_type in IMAGE_CONTENT_TYPES`
- `FileAttachment(BaseModel)`:
  - `id: UUID`
  - `filename: str` (значение `stored_filename`)
  - `content_type: str`
  - `size_bytes: int`
  - `url: str`
  - `is_image: bool`
- В `Transaction` (`core/entities/transaction.py`) добавляется поле `files: tuple[FileAttachment, ...] = ()`.

### 4.2. Исключения (`core/exceptions/file.py`, экспорт в `core/exceptions/__init__.py`)

- `FileTooLargeError(AppError)` — `status_code = 413`
- `StorageOperationError(AppError)` — `status_code = 502`
- `StorageUnavailableError(AppError)` — `status_code = 503`

### 4.3. Узкие протоколы (`core/protocols/file.py`)

Разделение интерфейсов (ISP):
- `ObjectStorage(Protocol)`:
  - `async def put_object(self, key: str, data: bytes, content_type: str) -> None`
  - `async def get_object(self, key: str) -> bytes`
- `FileUrlBuilder(Protocol)`:
  - `def build_url(self, storage_key: str) -> str`
- `FileWriter(Protocol)`:
  - `async def try_create(self, file: StoredFile) -> bool` (вставка с `ON CONFLICT DO NOTHING RETURNING id`; `True` — зарезервировано, `False` — имя или ключ заняты). Отсутствие conflict target необходимо для корректного разрешения гонки как по `(workspace_id, stored_filename)`, так и по глобальному `storage_key`.
- `FileNameReader(Protocol)` — используется загрузчиком:
  - `async def list_stored_filenames(self, workspace_id: UUID, stem: str, extension: str) -> list[str]`
- `FileLookup(Protocol)` — используется операциями и предпросмотром:
  - `async def get_by_ids(self, workspace_id: UUID, file_ids: Sequence[UUID]) -> list[StoredFile]` (строго `workspace_id = :workspace_id`, возвращает только существующие в данном воркспейсе файлы)
- `TransactionFileWriter(Protocol)`:
  - `async def replace_for_transaction(self, transaction_id: UUID, file_ids: Sequence[UUID]) -> None`
- `TransactionFileReader(Protocol)`:
  - `async def list_by_transaction_ids(self, transaction_ids: Sequence[UUID]) -> dict[UUID, list[StoredFile]]`
- `TransactionFileRepository` объединяет чтение и замену для сервисов операций, использующих оба метода.
  Пакетный `attach_to_transactions` остаётся методом реализации, но не входит в протоколы потребителей,
  которым он не нужен.

### 4.4. Валидация файлов (`core/services/file_validation.py`)

Чистый модуль без внешних зависимостей (кроме Pillow для проверки изображений):

1. **Проверка размера:**
   - `size == 0` -> `ClientError("Файл не может быть пустым")` (400).
   - `size > max_bytes` -> `FileTooLargeError("Превышен допустимый размер файла")` (413).
2. **Санитизация имени файла (`sanitize_filename`):**
   - Извлекается базовое имя (отбрасываются сегменты пути до `/` и `\`), удаляются null-байты и управляющие символы, ведущие точки и пробелы.
   - Определяется расширение в нижнем регистре (`.ext`); отсутствие расширения -> `ClientError("Укажите файл с допустимым расширением")` (400).
   - В `stem` небезопасные символы заменяются на `_`, повторяющиеся `_` схлопываются, крайние пробелы/точки/подчёркивания обрезаются; если `stem` пустой — используется `"file"`.
   - Длина `stem` ограничивается до 180 символов, чтобы с учётом постфикса-счётчика `_99999` и расширения `stored_filename` всегда укладывался в 255 символов.
3. **Запрет исполняемых файлов, скриптов и активного веб-контента:**
   - Явный запрещённый список расширений: `.exe`, `.dll`, `.com`, `.scr`, `.pif`, `.bat`, `.cmd`, `.sh`, `.bash`, `.zsh`, `.csh`, `.ksh`, `.ps1`, `.psm1`, `.psd1`, `.vbs`, `.vbe`, `.wsf`, `.wsh`, `.msi`, `.msp`, `.mst`, `.apk`, `.aab`, `.ipa`, `.dmg`, `.pkg`, `.app`, `.deb`, `.rpm`, `.appimage`, `.run`, `.bin`, `.elf`, `.so`, `.dylib`, `.sys`, `.drv`, `.js`, `.mjs`, `.cjs`, `.ts`, `.tsx`, `.jsx`, `.html`, `.htm`, `.xhtml`, `.shtml`, `.svg`, `.svgz`, `.php`, `.phtml`, `.phar`, `.py`, `.pyc`, `.pyo`, `.pyw`, `.rb`, `.pl`, `.cgi`, `.jsp`, `.jspx`, `.asp`, `.aspx`, `.jar`, `.war`, `.ear`, `.class`, `.wasm`, `.hta`, `.lnk`, `.url`, `.reg`, `.inf`, `.cpl`, `.chm`, `.iso`, `.img`, `.swf`, `.mht`, `.mhtml`.
   - Разрешённый список расширений и канонических MIME-типов:
     - Фотографии: `.jpg`/`.jpeg` (`image/jpeg`), `.png` (`image/png`), `.webp` (`image/webp`), `.gif` (`image/gif`), `.bmp` (`image/bmp`), `.avif` (`image/avif`).
     - Документы и архивы: `.pdf` (`application/pdf`), `.doc` (`application/msword`), `.docx` (`application/vnd.openxmlformats-officedocument.wordprocessingml.document`), `.xls` (`application/vnd.ms-excel`), `.xlsx` (`application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`), `.ppt` (`application/vnd.ms-powerpoint`), `.pptx` (`application/vnd.openxmlformats-officedocument.presentationml.presentation`), `.odt` (`application/vnd.oasis.opendocument.text`), `.ods` (`application/vnd.oasis.opendocument.spreadsheet`), `.odp` (`application/vnd.oasis.opendocument.presentation`), `.csv` (`text/csv`), `.txt` (`text/plain`), `.rtf` (`application/rtf`), `.md` (`text/markdown`), `.json` (`application/json`), `.xml` (`application/xml`), `.zip` (`application/zip`), `.rar` (`application/vnd.rar`), `.7z` (`application/x-7z-compressed`).
   - Расширение вне разрешённого списка (либо в запрещённом списке) -> `ClientError("Недопустимый тип файла")` (400).
4. **Проверка сигнатур (magic bytes) для всех файлов:**
   - Независимо от расширения отклоняются байты с заголовками:
     - PE/MZ (`b"MZ"`),
     - ELF (`b"\x7fELF"`),
     - Mach-O / Java class (`\xfe\xed\xfa\xce`, `\xfe\xed\xfa\xcf`, `\xce\xfa\xed\xfe`, `\xcf\xfa\xed\xfe`, `\xca\xfe\xba\xbe`),
     - Shebang (`b"#!"`).
   - Для текстовых/XML/JSON/CSV/MD/RTF форматов проверяется префикс (первые 4096 байт после декодирования/strip/lower) на отсутствие активного веб-контента: `<!doctype html`, `<html`, `<script`, `<svg`, `<?php`.
   - Для PDF проверяется заголовок `%PDF-`.
   - Для изображений проверяется фактический формат через Pillow (для AVIF — проверка ISOBMFF-сигнатуры `ftyp` + `avif`/`avis`, и при поддержке декодера Pillow считываются размеры): извлекаются фактический формат, `image_width`, `image_height`, `is_animated`. Несоответствие содержимого заявленному формату изображения или повреждённый файл -> `ClientError("Повреждённый или неподдерживаемый файл изображения")` (400).
   - Сервер всегда сохраняет и отправляет в S3 собственный канонический `content_type`, а не клиентский заголовок `UploadFile.content_type`.

### 4.5. Алгоритм уникального имени с защитой от гонок (`core/services/file.py`)

`FileService.upload(workspace_id, *, original_filename, data) -> FileAttachment`:
1. Запускает `validate_file(original_filename, data, max_bytes=self._max_bytes)` (для CPU-тяжёлой проверки изображений в API-слое вызывается через `run_in_threadpool`).
2. Строит базовый `stem` и `extension` (в нижнем регистре).
3. Подбирает и атомарно резервирует имя в цикле (до `MAX_NAME_ATTEMPTS = 25` попыток):
   - Запрашивает `existing = set(await self._files_reader.list_stored_filenames(workspace_id, stem, extension))`.
   - Вычисляет первого свободного кандидата:
     - если `f"{stem}{extension}"` отсутствует в `existing` -> `candidate = f"{stem}{extension}"`;
     - иначе находит минимальное `counter >= 1`, при котором `f"{stem}_{counter}{extension}"` отсутствует в `existing`.
   - Вычисляет ключ S3: `storage_key = f"{prefix}/{workspace_id}/{candidate}"` (если `prefix` не пуст) или `f"{workspace_id}/{candidate}"`.
   - Создаёт `StoredFile` с `id = self._ids.new()`, `created_at = self._clock.now()`.
   - Вызывает `created = await self._files_writer.try_create(stored_file)`.
     - В PostgreSQL `INSERT INTO files (...) VALUES (...) ON CONFLICT (workspace_id, stored_filename) DO NOTHING RETURNING id` сериализует конкурирующие транзакции на уникальном индексе: пока первая транзакция не завершила `commit`/`rollback`, вторая ждёт снятия блокировки, после `commit` первой получает `0` строк (`False`) и на следующей итерации цикла подбирает `{stem}_{counter+1}{extension}`.
     - Если за `MAX_NAME_ATTEMPTS` попыток зарезервировать имя не удалось -> `ConflictError("Не удалось сохранить файл из-за высокой конкуренции, повторите попытку")` (409).
4. После успешного резервирования в БД загружает объект в S3:
   `await self._storage.put_object(stored_file.storage_key, data, stored_file.content_type)`.
   - Если S3 возвращает ошибку -> выбрасывается `StorageOperationError` (502), зависимость `get_session` откатывает транзакцию PostgreSQL, осиротевшей записи в `files` не остаётся.
5. Формирует и возвращает `FileAttachment` с `url = self._url_builder.build_url(stored_file.storage_key)` (`f"{public_base_url}/{quote(storage_key, safe='/')}"`).

Такой порядок (сначала эксклюзивная бронь имени в транзакции БД, затем `put_object` в S3, затем `commit` БД) гарантирует, что две конкурентные загрузки файла `receipt.jpg` в один воркспейс **никогда** не перезапишут один и тот же ключ в S3.

### 4.6. S3-адаптер (`utils/s3_storage.py`)

Класс `S3ObjectStorage` реализует `ObjectStorage`:
- Принимает `S3Options(endpoint_url, region, bucket, access_key_id, secret_access_key, addressing_style, connect_timeout=5, read_timeout=30)`.
- Создаёт `boto3.client("s3", ...)` с `botocore.config.Config(s3={"addressing_style": options.addressing_style}, connect_timeout=..., read_timeout=..., retries={"max_attempts": 2, "mode": "standard"})`.
- `put_object(key, data, content_type)` вызывает синхронный `client.put_object(Bucket=..., Key=key, Body=data, ContentType=content_type)` через `await asyncio.to_thread(...)`.
- `get_object(key)` вызывает синхронный `client.get_object(Bucket=..., Key=key)` через `await asyncio.to_thread(...)`, читает `body = response["Body"].read()` и закрывает поток в `finally`.
- Исключения `BotoCoreError` / `ClientError` перехватываются, логируется только тип ошибки и код ответа S3 (без секретов, URL с кредами и содержимого файла) и выбрасывается `StorageOperationError("Не удалось обратиться к файловому хранилищу")` (502).
- `PublicFileUrlBuilder` (`utils/s3_storage.py`) строит публичный URL:
  `f"{self._public_base_url.rstrip('/')}/{quote(storage_key.lstrip('/'), safe='/')}"`.

### 4.7. Интеграция с `TransactionService`, `TopupService` и `ExpensePreview`

- **Общий хелпер вложений операций** (`core/services/transaction_files.py`, чтобы не дублировать логику между `TransactionService` и `TopupService` — DRY + SRP):
  - `normalize_file_ids(file_ids: Sequence[UUID]) -> list[UUID]` — удаляет дубликаты с сохранением порядка.
  - `validate_workspace_files(reader, workspace_id, file_ids)` — если список не пуст, вызывает `reader.get_by_ids(workspace_id, file_ids)`; если `len(found) != len(file_ids)` -> `NotFoundError("Файл не найден")` (404).
  - `attach_files_to_transactions(repo, url_builder, items: list[Transaction]) -> list[Transaction]` — батчевая подгрузка вложений одним SQL-запросом (`list_by_transaction_ids`) и преобразование в `tuple[FileAttachment, ...]`.
- **`TransactionService` и `TopupService`**:
  - `create_transaction` / `update_transaction` и `create_topup` / `update_topup` принимают опциональный `file_ids: Sequence[UUID] = ()`.
  - Валидируют принадлежность `file_ids` текущему `workspace_id` до записи, вызывают `replace_for_transaction(operation.id, unique_file_ids)` в той же транзакции, возвращают операцию с заполненным `files`.
  - `get_*` и `list_*` обогащают возвращаемые сущности `files` батчем без N+1.
  - Для связанного автопополнения `update_topup` и `delete_topup` по-прежнему возвращают `409 ConflictError`; вложения хранятся и редактируются на расходе.
- **ИИ-распознавание (`api/expense_preview.py`, `core/services/expense_preview_job.py`, `repositories/expense_preview_job.py`, `utils/expense_preview_tasks.py`)**:
  - `POST /api/workspaces/{workspace_id}/transactions/ai/preview`:
    - Принимает обычный JSON `ExpensePreviewInput` (через стандартную валидацию FastAPI, `read_preview_body` и `prepare_images` с base64 удаляются).
    - Поле `file_ids: list[UUID] = Field(min_length=1, max_length=3)`.
    - Дублирующиеся UUID в `file_ids` -> `400 ClientError("Изображения в задании не должны повторяться")`.
    - Через `FileLookup.get_by_ids(workspace_id, body.file_ids)` проверяет, что все файлы существуют и принадлежат `workspace_id` (иначе `404 NotFoundError("Файл не найден")`).
    - Для каждого файла (в исходном порядке `body.file_ids`) проверяет:
      - `file.content_type in AI_PREVIEW_IMAGE_CONTENT_TYPES` (`image/jpeg`, `image/png`, `image/webp`) и `file.image_width is not None and file.image_height is not None` -> иначе `400 ClientError("Загрузите корректное изображение JPEG, PNG или WebP")`;
      - `file.is_animated is not True` -> иначе `400 ClientError("Загрузите статичное изображение")`;
      - `file.size_bytes <= limits.image_bytes` -> иначе `413 ExpensePreviewTooLargeError("Превышен размер изображения")`;
      - `file.image_width * file.image_height <= limits.image_pixels` -> иначе `413 ExpensePreviewTooLargeError("Превышено разрешение изображения")`.
    - `fingerprint(job_request, file_ids)` рассчитывается от JSON-представления `job_request` и упорядоченного списка `file_ids`.
    - `ExpensePreviewJobInput` хранит `request`, `context`, `files: tuple[ExpensePreviewJobFile, ...]` (где `ExpensePreviewJobFile(file_id: UUID, storage_key: str, content_type: str)`).
    - `ExpensePreviewJobRepository.enqueue` в одной транзакции пишет `expense_preview_jobs`, `expense_preview_job_inputs` (только `snapshot`), `expense_preview_job_files` (`job_id`, `file_id`, `position`) и `expense_preview_outbox`.
  - **Celery worker (`utils/expense_preview_tasks.py`)**:
    - `ExpensePreviewJobRepository.start(job_id, now)` возвращает `ExpensePreviewJobInput` со списком `ExpensePreviewJobFile`, загруженным из `expense_preview_job_files JOIN files ORDER BY position`.
    - `recognize_preview(data, recognizer, storage, *, job_id=...)` в цикле по `file_ref in data.files`:
      1. проверяет `is_running(job_id)`;
      2. скачивает один файл из S3 `raw = await storage.get_object(file_ref.storage_key)`;
      3. формирует `RecognitionImage(file_ref.content_type, raw)` и вызывает `recognizer.extract(image, categories=categories)` под `asyncio.timeout(settings.ai_expense_timeout)`;
      4. освобождает ссылки (`del raw, image`) до перехода к следующему файлу, чтобы не держать все изображения задания в RAM одновременно.
  - **Подтверждение задания (`ExpensePreviewConfirmationService.confirm`)**:
    - После блокировки строки задания и проверок читает `job_file_ids = await self._jobs.list_file_ids(job_id)`.
    - Создаёт каждый расход через `self._expenses.create_transaction(..., file_ids=job_file_ids)` (либо создаёт расходы и вызывает `attach_to_transactions(created, job_file_ids)` в той же транзакции; предпочтительно передать `file_ids=job_file_ids` или прикрепить батчем после проверки принадлежности, чтобы все расходы получили одинаковый упорядоченный список вложений задания).
    - `mark_confirmed` отмечает задание подтверждённым и удаляет строки `expense_preview_job_files` для `job_id`.
- **CSRF и `multipart/form-data`**:
  - `OriginCheckMiddleware` уже проверяет заголовок `Origin` на всех небезопасных методах (`POST`, `PUT`, `PATCH`, `DELETE`) вне зависимости от `Content-Type`, включая `POST /api/workspaces/{workspace_id}/files`.
  - Валидация типа тела обеспечивается FastAPI: JSON-эндпоинты принимают только `application/json`, а эндпоинт загрузки файлов принимает только `multipart/form-data` (поле `file: UploadFile`); попытка отправить иной `Content-Type` отклоняется с 400.

---

## 5. Точные контракты HTTP API

### 5.1. Загрузка файла

- **Запрос:** `POST /api/workspaces/{workspace_id}/files`
  - Аутентификация: access-cookie (`require_workspace` -> `401` без сессии, `404` для чужого/несуществующего воркспейса).
  - CSRF: проверяется `Origin` по `CORS_ORIGINS` (`403` при чужом `Origin`).
  - `Content-Type: multipart/form-data`, обязательное поле `file` (один файл).
  - Проверка аутентификации и доступа к воркспейсу выполняется до чтения и разбора multipart.
  - До multipart-парсера ASGI middleware ограничивает фактическое тело запроса `FILE_MAX_BYTES + 64 КиБ`
    (ограниченный запас на заголовки и границы multipart), включая запросы без `Content-Length` и chunked.
    При превышении возвращается `413`; дополнительные файловые части и обычные поля запрещены.
  - Внутри обработчика файл читается чанками с отдельным лимитом `FILE_MAX_BYTES`.
    Все временные файловые ресурсы закрываются, в том числе при ошибках.
- **Успешный ответ:** `201 Created`, `application/json`:
  ```json
  {
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "filename": "receipt_1.jpg",
    "content_type": "image/jpeg",
    "size_bytes": 248310,
    "url": "http://localhost:9000/moneyhelper/11111111-.../receipt_1.jpg",
    "is_image": true
  }
  ```
- **Ошибки:**
  - `400` — отсутствует поле `file`, пустой файл (0 байт), запрещённое/неподдерживаемое расширение, несоответствие сигнатуре (исполняемый/скрипт/HTML/SVG/повреждённое изображение).
  - `401` — нет действительной сессии.
  - `403` — чужой `Origin`.
  - `404` — воркспейс не найден / чужой.
  - `409` — исчерпаны попытки подбора уникального имени при экстремальной конкуренции.
  - `413` — размер файла превышает `FILE_MAX_BYTES`.
  - `502` — ошибка записи в S3.
  - `503` — S3 не настроен (`s3_configured == False`).

### 5.2. Расходы (`/api/workspaces/{workspace_id}/transactions`)

- **Запрос `POST` и `PUT /{transaction_id}`:** добавлено опциональное поле `file_ids`:
  ```json
  {
    "wallet_id": "uuid",
    "category_id": "uuid",
    "amount": "150.00",
    "auto_topup_amount": null,
    "occurred_at": "2026-12-10T12:00:00",
    "exclude_from_analytics": false,
    "comment": "Обед",
    "file_ids": ["550e8400-e29b-41d4-a716-446655440000"]
  }
  ```
  - `file_ids: list[UUID] = Field(default_factory=list, max_length=20)`.
  - При `PUT` список `file_ids` полностью заменяет вложения операции (отсутствие поля эквивалентно `[]`).
  - Несуществующий или чужой `file_id` -> `404 {"detail": "Файл не найден"}`.
- **Ответ `TransactionOut` (`POST`, `PUT`, `GET`, `GET /{id}`):** добавлено поле `files`:
  ```json
  {
    "id": "uuid",
    "wallet_id": "uuid",
    "category_id": "uuid",
    "legs": [{ "currency_id": "uuid", "amount": "150.00" }],
    "occurred_at": "2026-12-10T12:00:00",
    "exclude_from_analytics": false,
    "comment": "Обед",
    "created_at": "2026-12-10T09:00:00Z",
    "updated_at": null,
    "auto_topup_amount": null,
    "workspace_amount": "150.00",
    "files": [
      {
        "id": "550e8400-e29b-41d4-a716-446655440000",
        "filename": "receipt_1.jpg",
        "content_type": "image/jpeg",
        "size_bytes": 248310,
        "url": "http://localhost:9000/moneyhelper/.../receipt_1.jpg",
        "is_image": true
      }
    ]
  }
  ```

### 5.3. Пополнения (`/api/workspaces/{workspace_id}/topups`)

- **Запрос `POST` и `PUT /{topup_id}`:** добавлено опциональное поле `file_ids: list[UUID] = Field(default_factory=list, max_length=20)`.
- **Ответ `TopupOut` (`POST`, `PUT`, `GET`, `GET /{id}`):** добавлено поле `files: list[FileAttachmentOut]` (та же форма, что и в `TransactionOut`).
- Поведение `PUT`/`DELETE` связанного автопополнения не меняется (`409`); вложения редактируются на связанном расходе.

### 5.4. ИИ-распознавание (`/api/workspaces/{workspace_id}/transactions/ai/...`)

- `GET /capability` -> `200 {"enabled": true | false}` (`true` только при непустом `AI_EXPENSE_API_KEY` **и** настроенном S3).
- `POST /preview` (заголовок `Idempotency-Key: <UUID>`, `Content-Type: application/json`):
  ```json
  {
    "wallet_id": "uuid",
    "category_ids": ["uuid"],
    "file_ids": ["uuid-1", "uuid-2"],
    "wallet_amount": "150.00",
    "auto_topup_amount": "1200.00"
  }
  ```
  - Ответ: `202 {"job_id": "uuid"}`.
  - Ошибки: `400` (пустой/длинный/дублирующийся `file_ids`, не JPEG/PNG/WebP, анимированное изображение, ошибки сумм/кошелька), `404` (отключено распознавание или чужой/несуществующий `workspace_id`/`wallet_id`/`category_id`/`file_id`), `409` (повтор `Idempotency-Key` с другим входом), `413` (размер или разрешение изображения превышает `ai_expense_max_image_bytes` / `ai_expense_max_image_pixels`).
- `POST /jobs/{job_id}/confirm` — контракт запроса и ответа (`201 {"ids": [...]}`) сохраняется без изменений; сервер автоматически прикрепляет все `file_ids` задания к каждому созданному расходу в той же транзакции.

---

## 6. Архитектура Frontend

### 6.1. `ApiClient` (`shared/api/FetchApiClient.ts`, `test/FakeApiClient.ts`, `shared/errors/`)

- В `FetchApiClient.execute`:
  - определяется `const isFormData = request.body instanceof FormData;`;
  - если `isFormData`, заголовок `Content-Type` **не добавляется** (браузер подставляет `multipart/form-data; boundary=...`), `body` передаётся как `request.body` напрямую;
  - иначе сохраняется текущее поведение (`Content-Type: application/json` + `JSON.stringify(request.body)`).
- В `FakeApiClient`: уже принимает `body?: unknown`, поэтому `FormData` передаётся в `requests` без изменений; добавляются unit-тесты на `FormData` для `FetchApiClient`.
- В `shared/api/parseApiError.ts`: при статусе `413` и строковом `detail` нормализуется `kind = "validation"` (или сохраняется `status = 413` + `detail`), чтобы пользователь получал понятный toast «Превышен допустимый размер файла» вместо общего сообщения; при `503` с текстовым `detail` показывается текст от сервера.

### 6.2. Иконки (`shared/ui/icons.ts`)

В `UI_ICONS` (не в `BUSINESS_ICONS`, чтобы сохранить 100% синхронизацию с `backend/src/core/icons.json`) добавляются иконки Lucide:
- `"paperclip": Paperclip`
- `"file-text": FileText`
- `"external-link": ExternalLink`
- `"upload": Upload`

### 6.3. Модуль вложений (`frontend/src/features/files/`)

- `FileAttachment.ts`:
  ```ts
  export interface FileAttachment {
    id: string;
    filename: string;
    content_type: string;
    size_bytes: number;
    url: string;
    is_image: boolean;
  }
  ```
- `useUploadFile.ts`:
  - хук TanStack Query (`useMutation`) отправляет `FormData` (поле `file`) через `api.post<FileAttachment>(`/api/workspaces/${workspaceId}/files`, formData, { timeoutMs: 60_000 })`;
  - при ошибке показывает понятный toast (используя `resolveErrorMessage` / `detail` от сервера).
- `FileAttachmentsField.tsx`:
  - presentational + управляемый компонент (`files: FileAttachment[]`, `onChange`, `onUploadingChange`, `disabled`);
  - кнопка выбора файлов (`height >= 44px`, иконка `paperclip`, подпись «Прикрепить файлы»), скрытый `<input type="file" multiple />`;
  - при выборе файлов немедленно запускает загрузку каждого файла через `useUploadFile` с отслеживанием активных загрузок (`pendingUploads`), отображая индикатор загрузки (`Spin` + имя файла) и вызывая `onUploadingChange(pendingCount > 0)`;
  - успешные загрузки добавляются в `files` через `onChange`; при ошибке конкретного файла остальные загрузки не блокируются, а пользователь получает toast;
  - отображение прикреплённых файлов:
    - изображения (`is_image === true`) — миниатюры (64×64, `objectFit: "cover"`) внутри `Image.PreviewGroup` (встроенный просмотрщик Ant Design с увеличением и перелистыванием), имя файла и кнопка открепления (`Icon name="x"`, `aria-label="Открепить файл ..."`), без вызова удаления в API;
    - остальные документы (`is_image === false`) — компактная строка/карточка на токенах темы (`theme.useToken()`) с иконкой `file-text`, именем файла, форматированным размером, ссылкой открытия в новой вкладке (`<a href={file.url} target="_blank" rel="noopener noreferrer">` с иконкой `external-link`) и кнопкой открепления.

### 6.4. Формы операций и карточка (`features/transactions/`)

- `Transaction.ts`:
  - в `Transaction` добавляется `files?: FileAttachment[]`;
  - в `TransactionFormValues` и `TopupFormValues` добавляется `file_ids?: string[]`.
- `TransactionForm.tsx` и `TopupForm.tsx`:
  - добавляют локальное состояние `attachments: FileAttachment[]` и `isUploadingFiles: boolean`;
  - при открытии формы `attachments` заполняется из `transaction?.files ?? []`, при «Добавить ещё» сбрасывается в `[]`;
  - в форму добавляется `FileAttachmentsField`;
  - кнопка отправки формы (`Создать`/`Сохранить`) имеет `disabled={... || isUploadingFiles}`, защищая от сохранения неполного списка вложений;
  - в payload `handleSubmit` передаётся `file_ids: attachments.map((file) => file.id)`.
- `TransactionCard.tsx`:
  - если у операции есть вложения (`(transaction.files?.length ?? 0) > 0`), в нижней строке карточки рядом с метаданными отображается компактный индикатор: иконка `paperclip` + число вложений (например `2`) с `aria-label="Вложений: 2"`;
  - при наличии вложений и вне `selectionMode` нажатие на индикатор (с `event.stopPropagation()`) открывает быстрый просмотр вложений операции (фотографии в `Image.PreviewGroup` / список документов со ссылками `target="_blank" rel="noopener noreferrer"` в компактном `Modal`/`Drawer`), при этом клик по остальной карточке как и раньше открывает форму редактирования.

### 6.5. ИИ-распознавание (`features/transactions/ai/`)

- `ExpenseDraftProvider.tsx`:
  - `ExpenseDraftState.photos: FileAttachment[]` (метаданные и UUID вместо `File` и blob-URL; очистка `URL.revokeObjectURL` удаляется).
- `ReceiptPhotos.tsx`:
  - при выборе 1..3 фотографий (JPEG/PNG/WebP, `0 < size <= 10_000_000`) немедленно загружает каждую фотографию через `useUploadFile`, показывая индикатор загрузки и сообщая родителю `onUploadingChange`;
  - превью отображаются по `photo.url` внутри `Image.PreviewGroup`; удаление убирает фото из списка черновика (без удаления из S3/БД);
  - `readPhoto` (base64) удаляется.
- `aiExpenseApi.ts` и `AiExpenseImport.tsx`:
  - `ExpensePreviewRequest` передаёт `file_ids: string[]` вместо `images: string[]`;
  - `AiExpenseImport.recognize()` отправляет `file_ids: photos.map((photo) => photo.id)` без чтения файлов в base64; кнопка «Распознать» заблокирована, пока идёт загрузка фотографий.

---

## 7. Тестирование и стратегия проверки

### Границы безопасности и эксплуатации

Публичный URL не является механизмом авторизации: любой обладатель ссылки может прочитать объект,
даже после удаления операции или воркспейса. Имена файлов и префикс воркспейса не считаются секретами.
Изоляция по владельцу применяется к загрузке и привязке файлов через API, а не к публичной выдаче S3.
Бакет следует размещать на отдельном origin; проверка расширений и сигнатур не заменяет антивирусную
проверку содержимого офисных документов и архивов. Настройка публичного чтения Selectel выполняется
оператором хранилища, автоматическая инициализация политики предусмотрена только для локального MinIO.
`S3_PUBLIC_BASE_URL` должен быть доступен браузеру (для мобильного клиента `localhost` не подходит);
при HTTPS-интерфейсе для файлов также требуется HTTPS.

### Автоматические и пользовательские проверки

- **Backend unit-тесты** (`tests/unit/`):
  - `FileValidation`: допустимые фото и документы, запрещённые расширения, подмена расширения (PE/ELF/Mach-O/shebang/HTML/SVG/PHP внутри `.txt`/`.jpg`), пустой файл, превышение `FILE_MAX_BYTES`, санитизация имени (пути, спецсимволы, кириллица, длинные имена).
  - `FileService`: генерация ключа `[prefix/]{workspace_id}/{stored_filename}`, постфикс-счётчик (`a.jpg` -> `a_1.jpg` -> `a_2.jpg`), повтор при конфликте имени (`try_create -> False`), отказ при сбое S3, корректная сборка `url`.
  - `TransactionService` / `TopupService`: прикрепление/замена/открепление `file_ids`, 404 при чужом/несуществующем `file_id`, сохранение `files` при чтении и списке.
  - `ExpensePreviewJobService` / `ExpensePreviewConfirmationService` / `recognize_preview`: валидация `file_ids` (тип, размер, пиксели, анимация, дубликаты, чужой воркспейс), последовательное скачивание фото из фейкового `ObjectStorage` в воркере (по одному), автоприкрепление файлов задания ко всем расходам при `confirm`.
- **Backend smoke-тесты** (`tests/smoke/`):
  - `POST /api/workspaces/{workspace_id}/files` (успех 201 с фейковым `ObjectStorage`, 400 запрещённый файл, 413 большой файл, 403 чужой `Origin`, 404 чужой воркспейс, 503 при ненастроенном S3).
  - Интеграция `file_ids` / `files` в `transactions`, `topups` и `transactions/ai/preview` + `confirm` на фейках без БД и без реальных вызовов LLM.
- **Backend инфраструктурные тесты** (`tests/infrastructure/`):
  - Применение миграции Alembic (`alembic upgrade head` + проверка новых таблиц, ограничений и отсутствия `images`/`media_types` в `expense_preview_job_inputs`).
  - Репозитории `FileRepository` (в т.ч. конкурентная вставка с одинаковым именем, `ON DELETE SET NULL` при удалении воркспейса), `TransactionFileRepository` (`ON DELETE CASCADE` при удалении операции с сохранением записи `files`), `ExpensePreviewJobRepository` (`expense_preview_job_files` при `enqueue`, `start`, `finish`, `confirm`, `remove`).
- **Frontend тесты** (`vitest` на `FakeApiClient`, без сети):
  - `FetchApiClient.test.ts` — проверка отправки `FormData` без `Content-Type: application/json` и без `JSON.stringify`.
  - `FileAttachmentsField.test.tsx` — немедленная загрузка, индикатор, превью фото, ссылка документа `target="_blank" rel="noopener noreferrer"`, открепление без вызова DELETE.
  - `TransactionForm.test.tsx`, `TopupForm.test.tsx`, `TransactionCard.test.tsx` — блокировка сохранения во время загрузки, передача `file_ids`, отображение вложений и индикатора в карточке.
  - `TransactionsPage.test.tsx` (ИИ-распознавание) — немедленная загрузка фото через `/files`, отправка `file_ids` в `/transactions/ai/preview` без base64.
- **Проверка на живом окружении (QualityGate):**
  - Поднять MinIO через `make infra`, проверить автосоздание публичного бакета; пересобрать и обновить backend/frontend, применить миграцию Alembic, проверить загрузку/просмотр фото и документов через API и браузер; для проверки ИИ-воркера использовать минимальный контрольный прогон (не более одного при необходимости, чтобы экономить ДС OpenRouter).
