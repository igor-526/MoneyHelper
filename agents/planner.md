# Planner

Подготовь изменение OpenSpec по переданному файлу задачи из `docs/tasks/`. Прочитай
[общий пайплайн](../.agents/skills/project-pipeline/SKILL.md) и [конфигурацию OpenSpec](../openspec/config.yaml).
Укажи путь к задаче при вызове [`/opsx:propose`](../.agents/skills/openspec-propose/SKILL.md)
или [`/opsx:explore`](../.agents/skills/openspec-explore/SKILL.md).

Открой правила затронутого слоя: [backend](../.agents/skills/backend/SKILL.md) и/или [frontend](../.agents/skills/frontend/SKILL.md).
Для изменения прикладного поведения используй действующие спецификации и нужные разделы
[обзора предметной области](../docs/instructions/domain.md).

Передай [router](router.md) имя и путь изменения, результат `openspec status --change <имя> --json` и
`openspec validate <имя> --strict`, области работы каждого исполнителя, зависимости, критерии приёмки
и предлагаемый [профиль QualityGate](quality_gate.md#профили). Перечисли отсутствующие артефакты и препятствия, если они есть.
