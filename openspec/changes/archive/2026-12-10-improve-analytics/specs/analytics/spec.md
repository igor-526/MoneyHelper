## MODIFIED Requirements

### Requirement: Фильтры набора операций
`GET /api/workspaces/{workspace_id}/analytics` SHALL принимать `wallet_id`, `category_id`, `wallet_ids`,
`category_ids`, `currency_id`, `type`, `date_from` и `date_to`, сужающие только набор операций в отчёте. Параметры
`wallet_ids` и `category_ids` SHALL приниматься в формате списка UUID через запятую (`OperationIds`), сохраняя
обратную совместимость с одиночными `wallet_id` и `category_id`. Внутри `wallet_ids` и внутри `category_ids` SHALL
действовать ИЛИ, а между разными фильтрами — И. Пустая строка (`wallet_ids=""` или `category_ids=""`) SHALL
разбираться в пустой список и возвращать ответ `200` с `buckets: []` и `unconverted_currencies: []`. Невалидный UUID
в `wallet_ids` или `category_ids` SHALL отклоняться с ответом `400` и JSON `detail`. Фильтр `category_ids` SHALL
отбирать операции строго по явно указанным идентификаторам категорий без автоматического включения потомков. Ни один
из этих фильтров SHALL NOT сужать набор пополнений воркспейса, используемый для расчёта среднего курса. В выборке
аналитики SHALL по-прежнему исключаться связанные автопополнения (`linked_expense_id IS NOT NULL`) и технические
записи для курса (`is_rate_only = True`), поэтому запрос с `type=income` учитывает только ручные денежные пополнения.
Временные параметры SHALL быть наивными ISO 8601 датами-временами без `Z` и UTC offset.

#### Scenario: Фильтры не влияют на курс
- **WHEN** запрос ограничен периодом, кошельками (`wallet_id` / `wallet_ids`) и категориями (`category_id` /
  `category_ids`), а подходящие пополнения относятся к другому кошельку или другой категории того же воркспейса
- **THEN** все подходящие пополнения воркспейса участвуют в расчёте среднего курса

#### Scenario: Значение со смещением отклоняется
- **WHEN** `date_from` или `date_to` содержит `Z` либо UTC offset
- **THEN** ответ 400 сообщает об ошибке соответствующего параметра

#### Scenario: Мультивыбор кошельков и категорий
- **WHEN** клиент отправляет `GET /api/workspaces/{workspace_id}/analytics?group_by=category&wallet_ids=<w1>,<w2>&category_ids=<c1>,<c2>`
- **THEN** ответ 200 включает только операции, относящиеся к одному из кошельков `w1` или `w2` И к одной из явно
  указанных категорий `c1` или `c2`
- **AND** операции дочерних категорий, не перечисленных в `category_ids`, не попадают в отчёт

#### Scenario: Пустой список в wallet_ids или category_ids
- **WHEN** клиент отправляет `wallet_ids=""` или `category_ids=""`
- **THEN** ответ 200 содержит `buckets: []` и `unconverted_currencies: []`

#### Scenario: Невалидный UUID в списке фильтров
- **WHEN** `wallet_ids` или `category_ids` содержит строку, не являющуюся корректным UUID
- **THEN** API возвращает 400 с JSON `detail`

#### Scenario: Обратная совместимость одиночных фильтров
- **WHEN** клиент отправляет одиночные `wallet_id` и/или `category_id` без `wallet_ids`/`category_ids`
- **THEN** отчёт фильтруется по указанному кошельку и/или категории как раньше

#### Scenario: Аналитика доходов учитывает только ручные пополнения
- **WHEN** клиент запрашивает `GET /api/workspaces/{workspace_id}/analytics?group_by=category&type=income` при наличии
  в воркспейсе ручного пополнения, связанного автопополнения (`linked_expense_id IS NOT NULL`) и записи
  `is_rate_only=True`
- **THEN** в корзинах `income` учитывается только ручное денежное пополнение
