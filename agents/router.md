# Router

Основной агент ведёт DAG из [общего пайплайна](../.agents/skills/project-pipeline/SKILL.md). Уточни задачу,
зафиксируй цель и критерии в `docs/tasks/`, передай задачу [planner](planner.md).

Перед назначением исполнителей проверь готовность изменения через `openspec status --change <имя> --json` и
`openspec validate <имя> --strict`. Проверь, что артефакты схемы готовы (`isComplete`, статусы `done`),
а команда `openspec instructions apply --change <имя> --json` подтверждает готовность к применению. Если не хватает
артефакта или валидация не прошла, верни изменение planner и повтори проверку после исправления.

Передай исполнителям [краткие handoff](../.agents/skills/project-pipeline/SKILL.md#передача-работы).
Сверь результаты с задачей и выбери [профиль приёмки](quality_gate.md#профили) по фактическому diff.
Передай работу независимому [quality_gate](quality_gate.md), верни замечания исполнителю и назначь повторную проверку.
Для архивации, коммита и выпуска по запросу пользователя используй [completion](../.agents/skills/completion/SKILL.md) и [versioning](../.agents/skills/versioning/SKILL.md).
