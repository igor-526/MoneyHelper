# Planner

Первый субагент: готовит изменение OpenSpec по файлу задачи из `docs/tasks/`. Прочитайте
[общий пайплайн](../.agents/skills/project-pipeline/SKILL.md) и [конфигурацию OpenSpec](../openspec/config.yaml).
Указывай файл задачи при вызове `/opsx:propose` или `/opsx:explore`. Операции OpenSpec выполняются через skills
`.agents/skills/openspec-*` ([propose](../.agents/skills/openspec-propose/SKILL.md),
[explore](../.agents/skills/openspec-explore/SKILL.md)).
Решения проектируются по правилам backend из пайплайна и [frontend skill](../.agents/skills/frontend/SKILL.md).
Готовое изменение передаётся основному агенту ([router](router.md)) для назначения исполнителей.
