# Router

Основной агент. Прочитайте [общий пайплайн](../.agents/skills/project-pipeline/SKILL.md) и выполняйте шаги
основного агента в DAG: уточнение задачи и её файл в `docs/tasks/`, назначение субагентов [planner](planner.md),
[backend](backend.md), [frontend](frontend.md) и [quality_gate](quality_gate.md), согласование их работы, проверка
результата на соответствие задаче, возврат замечаний QualityGate исполнителям и повторная проверка.
Завершение задачи — по skills [completion](../.agents/skills/completion/SKILL.md) и
[versioning](../.agents/skills/versioning/SKILL.md).
