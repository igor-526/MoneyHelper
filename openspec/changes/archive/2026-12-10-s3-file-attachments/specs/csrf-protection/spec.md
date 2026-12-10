## MODIFIED Requirements

### Requirement: Только JSON
Небезопасные эндпоинты API SHALL принимать тело в формате `application/json`, за исключением эндпоинта загрузки файлов `POST /api/workspaces/{workspace_id}/files`, который принимает `multipart/form-data`. Тело в форме `application/x-www-form-urlencoded`, `text/plain` или `multipart/form-data` на JSON-эндпоинтах MUST отклоняться ошибкой валидации (400) и не приводить к изменениям. Проверка заголовка `Origin` в `OriginCheckMiddleware` MUST применяться ко всем небезопасным методам, включая `multipart/form-data`.

#### Scenario: Форма вместо JSON
- **WHEN** на `POST /api/auth/login` приходит `application/x-www-form-urlencoded`
- **THEN** ответ 400, вход не выполнен

#### Scenario: Загрузка файла с чужого Origin
- **WHEN** браузер отправляет `POST /api/workspaces/{workspace_id}/files` с `Content-Type: multipart/form-data` и заголовком `Origin`, отсутствующим в `CORS_ORIGINS`
- **THEN** `OriginCheckMiddleware` отклоняет запрос со статусом `403 Forbidden` до обработки файла
