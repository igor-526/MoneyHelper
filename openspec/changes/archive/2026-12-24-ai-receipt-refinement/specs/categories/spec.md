# categories Delta Specification

## ADDED Requirements

### Requirement: Описание категории для ИИ
Категория SHALL иметь необязательное поле `ai_description` длиной до 500 символов. `POST` и `PUT` категорий SHALL
принимать его, обрезать пробелы по краям и сохранять пустое значение как `null`. `CategoryOut` SHALL возвращать поле.

#### Scenario: Сохранение описания
- **WHEN** пользователь создаёт категорию с `ai_description = "  Молоко, сыр  "`
- **THEN** ответ 201 содержит `ai_description = "Молоко, сыр"`

#### Scenario: Слишком длинное описание
- **WHEN** `ai_description` длиннее 500 символов
- **THEN** ответ 400 с ошибкой валидации

#### Scenario: Очистка описания
- **WHEN** `PUT` отправлен с пустым или состоящим из пробелов `ai_description`
- **THEN** категория сохраняется с `ai_description = null`
