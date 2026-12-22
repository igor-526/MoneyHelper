# Frontend MoneyHelper

Правила разработки frontend — в [frontend skill](../../.agents/skills/frontend/SKILL.md), команды —
[makefile.md](makefile.md).

## Запуск

Frontend (нужен Node.js 22+; backend должен быть запущен, а `CORS_ORIGINS` в `backend/.env` содержать
`http://localhost:5173`):

```bash
cp frontend/.env.example frontend/.env   # VITE_API_URL, по умолчанию http://localhost:8201
make fe-dev                              # http://localhost:5173
make fe-preview                          # сборка + предпросмотр: так проверяется PWA (service worker выключен в dev)
```

Для проверки на телефоне откройте dev-сервер по адресу компьютера в локальной сети (`npm --prefix frontend run dev -- --host`)
и добавьте этот origin в `CORS_ORIGINS`. Установка PWA и service worker работают только по HTTPS или на `localhost`.

## Контейнер

`make fe-docker-build` собирает образ (nginx + production-сборка) с параметрами из `frontend/.env`, `make fe-docker`
запускает его на порту `EXPOSE_FE_PORT` (по умолчанию 3200).
