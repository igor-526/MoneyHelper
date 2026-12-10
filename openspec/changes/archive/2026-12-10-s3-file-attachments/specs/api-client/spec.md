## ADDED Requirements

### Requirement: Отправка multipart FormData через API-клиент
`FetchApiClient` SHALL поддерживать передачу экземпляра `FormData` в `body` без сериализации через `JSON.stringify` и без принудительной установки заголовка `Content-Type: application/json`, чтобы браузер автоматически сформировал `multipart/form-data` с корректным `boundary`. `FakeApiClient` MUST поддерживать `FormData` в тестах.

#### Scenario: Загрузка файла через FormData
- **WHEN** клиент вызывает `api.post("/api/workspaces/{id}/files", formData)`
- **THEN** `FetchApiClient` отправляет `formData` напрямую в `fetch`, включает `credentials: "include"` и не добавляет заголовок `Content-Type: application/json`
