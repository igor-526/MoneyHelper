# Агентные инструкции: загрузка по инструментам

Единый источник правил — [AGENTS.md](../../AGENTS.md), роли [agents/](../../agents/router.md) и skills
`.agents/skills/`. Проектные skills: `project-pipeline`, `backend`, `frontend`, `versioning`, `completion`, `smoke`; их
`SKILL.md` содержит YAML `name` / `description` и инструкцию на русском. OpenSpec-skills `openspec-*` сгенерированы
CLI OpenSpec (`generatedBy` во frontmatter) и лежат там же. Адаптеры инструментов только ссылаются на источник
и не копируют правила. Вход направляет к общему ядру и назначенной роли. Переходи к профильным
skills по области задачи.

| Инструмент | Вход и обнаружение skills |
|---|---|
| Codex CLI | корневой `AGENTS.md`; skills из `.agents/skills` |
| Cursor | `.cursor/rules/project.mdc` (`alwaysApply: true`) направляет к `AGENTS.md`; skills из `.agents/skills` |
| Claude Code | `.claude/CLAUDE.md` импортирует `../AGENTS.md`; `.claude/skills/<skill>/SKILL.md` — тонкие адаптеры проектных skills; `.claude/commands/opsx/*.md` — тонкие адаптеры команд `/opsx:*` к OpenSpec-skills; `.claude/settings.json` задаёт русский язык |
| Другой CLI | явный prompt: «Прочитай AGENTS.md, общий пайплайн и файл назначенной роли … для задачи …» |

## Синхронизация

- Правила меняются только в `AGENTS.md`, `agents/` и `.agents/skills/`. Адаптеры содержат метаданные discovery
  и путь к канону, поэтому при правке канона не меняются.
- Новый проектный skill получает такой же тонкий адаптер `.claude/skills/<имя>/SKILL.md`.
- Копий OpenSpec-skills в `.claude/skills/` нет. После обновления CLI OpenSpec сгенерированные skills переносятся
  в `.agents/skills/`, а команды `/opsx:*` снова заменяются адаптерами.
