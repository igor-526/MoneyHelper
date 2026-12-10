## ADDED Requirements

### Requirement: Вложения к пополнениям
Система SHALL поддерживать прикрепление и открепление файлов воркспейса к ручным пополнениям через опциональное поле `file_ids` в запросах `POST /api/workspaces/{workspace_id}/topups` и `PUT /api/workspaces/{workspace_id}/topups/{topup_id}`, а также возвращать упорядоченный список вложений `files` (`id`, `filename`, `content_type`, `size_bytes`, `url`, `is_image`) во всех ответах пополнений (`POST`, `PUT`, `GET`, `GET /{id}`).

#### Scenario: Создание и редактирование пополнения с вложениями
- **WHEN** пользователь создаёт пополнение с `file_ids` файлов своего воркспейса, а затем обновляет его новым списком `file_ids`
- **THEN** API возвращает `201 Created` и `200 OK` соответственно с актуальным списком `files` и публичными `url`; откреплённые файлы остаются в таблице `files` и в S3

#### Scenario: Изоляция файлов при создании пополнения
- **WHEN** пользователь передаёт в `file_ids` пополнения идентификатор файла чужого воркспейса или несуществующий UUID
- **THEN** API возвращает `404 Not Found` с `{"detail": "Файл не найден"}`

#### Scenario: Удаление пополнения с вложениями
- **WHEN** пользователь удаляет пополнение через `DELETE /api/workspaces/{workspace_id}/topups/{topup_id}` или `POST /api/workspaces/{workspace_id}/topups/bulk/delete`
- **THEN** связи `transaction_files` удаляются каскадом вместе с пополнением, а записи в таблице `files` и объекты в S3 не удаляются
