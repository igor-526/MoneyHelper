# AGENTS.md

Вход для агентов и разработчиков монорепозитория MoneyHelper. Общее описание проекта — в [README.md](README.md).

## Язык

- Все агенты общаются **только на русском языке**.
- Все артефакты OpenSpec (proposal, specs, design, tasks) — только на русском. На английском остаются структурные
  ключевые слова формата (`## ADDED Requirements`, `### Requirement:`, `#### Scenario:`, `WHEN`/`THEN`/`AND`,
  `SHALL`/`MUST`), идентификаторы кода, имена файлов и команды.
- Комментарии и docstring в коде — на русском, только если они действительно нужны (код должен быть самодокументируемым).
  Правила обязательных docstring и описаний полей Pydantic-моделей — в разделе
  [«Сущности и схемы»](.agents/skills/backend/api.md#сущности-и-схемы).

## Порядок чтения

1. Прочитай [общий пайплайн](.agents/skills/project-pipeline/SKILL.md) и инструкцию назначенной роли.
   Без назначения вход — [router](agents/router.md). Остальные роли — [planner](agents/planner.md),
   [backend](agents/backend.md), [frontend](agents/frontend.md), [quality_gate](agents/quality_gate.md).
2. Для работы с OpenSpec прочитай [конфигурацию](openspec/config.yaml) и skill нужной команды
   в `.agents/skills/openspec-*` (`/opsx:*`).
3. Профильные правила выбирай по роли и области изменения. Запуск и эксплуатация описаны в `docs/instructions/`.
   Точки входа Codex, Cursor и Claude Code — в [инструкции по инструментам](docs/instructions/agents.md).
