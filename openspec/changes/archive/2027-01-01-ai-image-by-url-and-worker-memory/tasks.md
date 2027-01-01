## 1. Настройки, протокол S3 и адаптер

- [x] 1.1 Добавить в `backend/src/settings.py` поле `ai_expense_image_mode` с alias `AI_EXPENSE_IMAGE_MODE`, значениями `url` и `inline` и значением по умолчанию `inline`. Отклонять иное значение. Добавить пример в `backend/.env.example`. Не читать секреты из `backend/.env`.
- [x] 1.2 Добавить узкий протокол `S3PresignedGetUrlProtocol` в `backend/src/core/protocols/utils/s3_protocol.py` и реэкспорт пакета. Не расширять `S3UrlBuilderProtocol`.
- [x] 1.3 Реализовать выдачу предподписанной ссылки на чтение в `backend/src/utils/s3.py` сроком 300 секунд через клиент S3 и `S3_ENDPOINT_URL`. Не подписывать ссылку через `S3_PUBLIC_BASE_URL`. Не писать в журнал query и параметры подписи.
- [x] 1.4 Собрать протокол и режим изображения в `backend/src/depends/`. `core` settings не читает. Добавить fake в `backend/tests/fakes/s3.py`.

## 2. Передача изображения модели и сервис распознавания

- [x] 2.1 Расширить внутреннюю схему `RecognitionImage`: либо байты, либо URL. Сохранить сигнатуру `ReceiptExtractorProtocol.extract`.
- [x] 2.2 В `backend/src/clients/ai.py` в режиме `url` передавать ссылку в `image_url.url` без `_prepare_jpeg` и без Pillow. В режиме `inline` сохранить data URL. В `_resize_source` выставить `reducing_gap=2.0`, порог 12 Мпикс не снижать.
- [x] 2.3 В `receipt_recognition_service._extract_photos` в режиме `url` не вызывать `get_object`: брать `storage_key`, запрашивать новую предподписанную ссылку на каждый запрос извлечения, включая повтор. В режиме `inline` сохранить скачивание файла.
- [x] 2.4 Не журналировать предподписанную ссылку с подписью в worker, клиенте модели и адаптере S3. Диагностика сбоя не сохраняет URL и подпись.

## 3. Запуск worker

- [x] 3.1 В `.docker-compose/docker-compose.be.yml` и `backend/.helm/values.yaml` задать `--concurrency=2` и `--max-tasks-per-child=20` для `expense-preview-worker`.
- [x] 3.2 Обновить `backend/tests/infrastructure/test_expense_preview_jobs.py`: параллелизм 2, третье задание ждёт освобождения процесса.
- [x] 3.3 Проверить согласованность таймаутов при `--concurrency=2`: `AI_EXPENSE_TIMEOUT=120`, `CELERY_TASK_SOFT_TIME_LIMIT=380`, `CELERY_TASK_TIME_LIMIT=400`, `CELERY_VISIBILITY_TIMEOUT=600`. Значения не менять, если валидатор Settings проходит.

## 4. Тесты

- [x] 4.1 Unit-тесты клиента модели: режим `url` кладёт ссылку в запрос и не вызывает подготовку JPEG; режим `inline` по-прежнему готовит data URL.
- [x] 4.2 Unit-тесты сервиса распознавания: в режиме `url` нет `get_object`; повтор извлечения получает новую ссылку; в режиме `inline` файл скачивается.
- [x] 4.3 Unit-тесты адаптера S3 и Settings: срок жизни ссылки 300 секунд покрывает `AI_EXPENSE_TIMEOUT`; недопустимый режим отклоняется; fake выдаёт различимые ссылки на повторный вызов.
- [x] 4.4 Unit-тест журнала: при сбое извлечения в режиме `url` в логе нет параметров подписи предподписанной ссылки.
- [x] 4.5 Smoke-тест не добавлять: контракт эндпоинтов не меняется.

## 5. Документация и журнал изменений

- [x] 5.1 Обновить упоминание `--concurrency=3` в `docs/tasks/051_ai_expense_preview_jobs.md` на `--concurrency=2` и `--max-tasks-per-child=20`.
- [x] 5.2 Описать режим изображения, локальный `inline` и параметры worker в `docs/instructions/deploy.md` и `docs/instructions/backend.md`.
- [x] 5.3 Обновить раздел «Не выпущено» в `CHANGELOG.md`: крупные фото чеков распознаются без обрыва обработки. Не описывать внутренние параметры worker.

## 6. Независимый QualityGate — QG-FULL

- [x] 6.1 Сверить реализацию с дельтами OpenSpec, правилами backend и решениями `design.md`. Выполнить последовательно `make format`, `make lint`, `make test`, затем `make test-infra`. Проверить `git diff --check` и `openspec validate ai-image-by-url-and-worker-memory --strict`.
- [x] 6.2 Пересобрать и перезапустить backend и worker на установке `moneyhelper`. Проверить команду worker: `--concurrency=2` и `--max-tasks-per-child=20`. Smoke pytest не требуется: контракт эндпоинтов не меняется. Frontend не пересобирать, если diff его не затрагивает. В отчёте указать выполненные проверки, результаты и причину пропуска smoke.
