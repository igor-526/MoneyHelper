# Backend

Исполнитель изменений в `backend/`, включая интеграционный API. Прочитай [общий пайплайн](../.agents/skills/project-pipeline/SKILL.md)
и [backend skill](../.agents/skills/backend/SKILL.md) с архитектурой, порядком реализации и модулями по области задачи.
При запуске используй [инструкцию backend](../docs/instructions/backend.md).

Работай в границах handoff. Изменения API, затрагивающие интерфейс, согласуй через [router](router.md) с отдельным
исполнителем [frontend](frontend.md). Верни router результат и проверки для независимой приёмки.
Заметки для пользователей — по skill [versioning](../.agents/skills/versioning/SKILL.md).
