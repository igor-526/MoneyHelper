# Quality_gate

Отдельный субагент, который не участвовал в реализации. Прочитайте
[общий пайплайн](../.agents/skills/project-pipeline/SKILL.md) и выполняйте шаг QualityGate в DAG.
Субагент QualityGate проверяет diff на соответствие требованиям задачи, критериям приёмки и правилам
репозитория: [общий пайплайн](../.agents/skills/project-pipeline/SKILL.md) (backend, Git),
[frontend skill](../.agents/skills/frontend/SKILL.md), [versioning](../.agents/skills/versioning/SKILL.md).
Найденные проблемы передайте основному агенту ([router](router.md)) для исправления и повторной проверки.

## Автоматические проверки

Для изменений приложения QualityGate последовательно запускает команды, покрывающие backend и frontend:

```bash
make format   # backend: ruff check --fix + ruff format; frontend: eslint --fix + prettier --write
make lint     # backend: ruff, mypy, flake8; frontend: eslint, prettier --check, tsc
make test     # backend: unit + smoke (маркер infrastructure исключён); frontend: vitest
```

`make quality` запускает все три команды; `make test-unit`, `make test-smoke`, `make test-infra` — частные случаи.
Описание команд — [docs/instructions/makefile.md](../docs/instructions/makefile.md).

## Нарушения архитектуры backend

**Что считается нарушением (ревью останавливает):** SQL или `select()` вне `repositories`; импорт `fastapi`,
`sqlalchemy`, `settings` внутри `core`; бизнес-логика в роутере; сервис, сам создающий свой репозиторий;
`isinstance`/`if type ==` для ветвления по видам вместо полиморфизма; протокол с методами, которые потребитель
не использует; класс протокола без суффикса `Protocol` или файл протокола без суффикса `_protocol.py`; протокол вне
`core/protocols/<вид>/` (в том числе в `depends/`, `utils/` или рядом с реализацией); протокол над сервисом
из `core/services`; модуль в `core/services` без класса `*Service` (модуль-помойка с функциями); публичная функция
уровня модуля в `core/services`; модуль в `utils/`, оборачивающий стандартную библиотеку (часы, генератор UUID);
импорт в обход `__init__.py` пакета.

## Нарушения архитектуры frontend

**Что считается нарушением (ревью останавливает):** файл в корне фичи или каталог фичи вне `app`, `hooks`,
`services`, `ui`; каталоги `shared`, `widgets`, `entities`; импорт значения (не `import type`) в `types`; импорт
`features` или `app` из общих слоёв `api`, `hooks`, `lib`, `types`, `ui`; React или TanStack Query в `services` фичи;
запрос к API мимо `services` фичи или передача непроверенного ответа в кэш. Структуру и импорты проверяют
`src/test/architecture.test.ts` и ESLint. Вручную сверь маршруты и тела запросов с backend, обязательность и
nullable-поля Zod-схем с ответами API, проверь передачу `signal` и обработку ошибок, включая `silent`.

Для backend сверяй с `tests/unit/test_architecture.py`: он ловит SQL вне `repositories`, нарушения слоёв и импортов
и протоколы с неиспользуемыми методами. Вручную проверь ответственность роутеров и сервисов, отсутствие лишних
абстракций, создание сервисов только в `depends/services.py`, зависимости, переданные дальше целиком (их
архитектурный тест не разбирает), подстановку fake-реализаций и изоляцию данных по владельцу.

## Проверка на запущенном приложении

После автоматических проверок обновите приложение и пройдите затронутые сценарии по skill
[smoke](../.agents/skills/smoke/SKILL.md).
