# operation-filters Delta Specification

## ADDED Requirements

### Requirement: Фильтрация операций по тегам

`GET /api/workspaces/{workspace_id}/transactions` и `GET /api/workspaces/{workspace_id}/topups` SHALL принимать
необязательные query-параметры `tags` (список тегов через запятую, нормализуемый к нижнему регистру) и `untagged`
(`bool`, по умолчанию `false`). Семантика отбора:
- когда `tags` не передан и `untagged=false`, ограничение по тегам не применяется;
- когда передан непустой `tags` и `untagged=false`, выбираются операции, содержащие хотя бы один из указанных тегов (ИЛИ);
- когда `tags` не передан (или пуст) и `untagged=true`, выбираются только операции с пустым списком тегов;
- когда передан непустой `tags` и `untagged=true`, выбираются операции, содержащие хотя бы один из указанных тегов
  ИЛИ не имеющие тегов;
- когда `tags=""` (пустая строка) и `untagged=false`, ответ `200` SHALL возвращать `items: []` и `total: 0`.

Условие по тегам SHALL объединяться через И с остальными фильтрами (`wallet_ids`, `category_ids`, `comment_query`,
`date_from`, `date_to`, одиночными `wallet_id`/`category_id`) и применяться до `limit`/`offset` одинаково для `items`
и `total`. Невалидный элемент в `tags` (например `#такси`, пробел внутри тега, длина > 50) SHALL отклоняться с `400`.

#### Scenario: Отбор по нескольким тегам (ИЛИ) и комбинация с другими фильтрами (И)

- **WHEN** клиент запрашивает `GET /api/workspaces/{workspace_id}/transactions?tags=кафе,такси&wallet_ids=<w1>`
- **THEN** ответ `200` содержит только расходы кошелька `w1`, у которых есть тег `кафе` или `такси`
- **AND** `total` соответствует числу совпавших операций до пагинации

#### Scenario: Отбор операций без тегов и комбинация с конкретным тегом

- **WHEN** клиент запрашивает `GET /api/workspaces/{workspace_id}/topups?untagged=true`
- **THEN** ответ `200` содержит только пополнения с `tags: []`
- **WHEN** клиент запрашивает `GET /api/workspaces/{workspace_id}/topups?tags=обмен&untagged=true`
- **THEN** ответ `200` содержит пополнения с тегом `обмен` и пополнения с `tags: []`

#### Scenario: Пустой выбор тегов

- **WHEN** клиент запрашивает `GET /api/workspaces/{workspace_id}/transactions?tags=` без `untagged=true`
- **THEN** ответ `200` содержит `items: []` и `total: 0`

#### Scenario: Невалидный тег в фильтре и изоляция воркспейса

- **WHEN** клиент передаёт `tags=#еда` или обращается к чужому воркспейсу
- **THEN** невалидный тег возвращает `400` с JSON `detail`, а чужой воркспейс — `404`
