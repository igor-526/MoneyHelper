# AGENTS.md

Вход для агентов и разработчиков монорепозитория MoneyHelper. Общее описание проекта — в [README.md](README.md).

## Язык

- Все агенты общаются **только на русском языке**.
- Все артефакты OpenSpec (proposal, specs, design, tasks) — только на русском. На английском остаются структурные
  ключевые слова формата (`## ADDED Requirements`, `### Requirement:`, `#### Scenario:`, `WHEN`/`THEN`/`AND`,
  `SHALL`/`MUST`), идентификаторы кода, имена файлов и команды.
- Комментарии и docstring в коде — на русском, только если они действительно нужны (код должен быть самодокументируемым).
  Исключение — обязательные docstring и описания полей Pydantic-моделей backend (раздел «Сущности и схемы»
  [общего пайплайна](.agents/skills/project-pipeline/SKILL.md)).

## Порядок чтения

1. Перед проектированием и реализацией прочитай этот файл и конфигурацию OpenSpec
   [openspec/config.yaml](openspec/config.yaml).
2. [Общий пайплайн](.agents/skills/project-pipeline/SKILL.md) — DAG ролей, Git и правила backend.
3. Назначенная роль: [router](agents/router.md), [planner](agents/planner.md), [backend](agents/backend.md),
   [frontend](agents/frontend.md), [quality_gate](agents/quality_gate.md). Без назначенной роли вход — router.
4. Skills по области и операции: [frontend](.agents/skills/frontend/SKILL.md),
   [versioning](.agents/skills/versioning/SKILL.md), [completion](.agents/skills/completion/SKILL.md),
   [smoke](.agents/skills/smoke/SKILL.md). OpenSpec — skills `.agents/skills/openspec-*` (команды `/opsx:*`).
5. Запуск и эксплуатация — `docs/instructions/`: [backend](docs/instructions/backend.md),
   [frontend](docs/instructions/frontend.md), [Makefile](docs/instructions/makefile.md),
   [деплой](docs/instructions/deploy.md). Загрузка инструкций в Codex, Cursor и Claude Code —
   [agents.md](docs/instructions/agents.md).
