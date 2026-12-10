# csrf-protection Specification

## Purpose
Защита от CSRF: проверка заголовка Origin на небезопасных методах по CORS_ORIGINS, JSON-only тело, доставка отказа без CORS-заголовков для чужого origin.

## Requirements

### Requirement: Проверка Origin
Для небезопасных методов (`POST`, `PUT`, `PATCH`, `DELETE`) приложение SHALL проверять заголовок `Origin`: если он присутствует и его значение не входит в `CORS_ORIGINS`, запрос MUST быть отклонён ответом 403 с JSON `{"detail": ...}` до выполнения обработчика. Значение `Origin: null` MUST отклоняться. Запрос без заголовка `Origin` (не браузерный клиент) допускается. Безопасные методы (`GET`, `HEAD`, `OPTIONS`) не проверяются.

#### Scenario: Разрешённый origin
- **WHEN** `POST /api/auth/login` приходит с `Origin`, входящим в `CORS_ORIGINS`
- **THEN** запрос обрабатывается

#### Scenario: Чужой origin
- **WHEN** `POST /api/auth/logout` приходит с `Origin: https://evil.example`
- **THEN** ответ 403, состояние не изменилось, cookies не удалены и не установлены

#### Scenario: Origin null
- **WHEN** запрос приходит с `Origin: null`
- **THEN** ответ 403

#### Scenario: Безопасный метод
- **WHEN** `GET /api/auth/me` приходит с чужим `Origin`
- **THEN** проверка Origin не применяется (доступ ограничивает CORS в браузере)

#### Scenario: Preflight
- **WHEN** приходит `OPTIONS` для разрешённого origin
- **THEN** он обрабатывается CORS-middleware без отказа по Origin

### Requirement: Формат отказа
Ответ 403 от проверки Origin SHALL быть JSON `{"detail": "..."}` с текстовым `detail` на русском и MUST NOT содержать заголовок `access-control-allow-origin` для отклонённого origin. Проверка MUST выполняться до обработчика и до чтения тела запроса и не должна раскрывать состояние сессии.

#### Scenario: Отказ без CORS-заголовков
- **WHEN** запрос с чужим `Origin` отклонён
- **THEN** ответ 403 с JSON `detail` и без `access-control-allow-origin`

### Requirement: Только JSON
Небезопасные эндпоинты API SHALL принимать тело в формате `application/json`, за исключением эндпоинта загрузки файлов `POST /api/workspaces/{workspace_id}/files`, который принимает `multipart/form-data`. Тело в форме `application/x-www-form-urlencoded`, `text/plain` или `multipart/form-data` на JSON-эндпоинтах MUST отклоняться ошибкой валидации (400) и не приводить к изменениям. Проверка заголовка `Origin` в `OriginCheckMiddleware` MUST применяться ко всем небезопасным методам, включая `multipart/form-data`.

#### Scenario: Форма вместо JSON
- **WHEN** на `POST /api/auth/login` приходит `application/x-www-form-urlencoded`
- **THEN** ответ 400, вход не выполнен

#### Scenario: Загрузка файла с чужого Origin
- **WHEN** браузер отправляет `POST /api/workspaces/{workspace_id}/files` с `Content-Type: multipart/form-data` и заголовком `Origin`, отсутствующим в `CORS_ORIGINS`
- **THEN** `OriginCheckMiddleware` отклоняет запрос со статусом `403 Forbidden` до обработки файла
