# Деплой и CI/CD

Развёртывание выполняется GitHub Actions при `push` в ветку `release`. Ограничения агентов для этой ветки —
раздел «Git» [общего пайплайна](../../.agents/skills/project-pipeline/SKILL.md); выпуск версии и тег —
[versioning](../../.agents/skills/versioning/SKILL.md).

| Workflow | Job | Что делает |
|---|---|---|
| [backend.yml](../../.github/workflows/backend.yml) | `test` | `uv sync --locked`, `make lint`, `make test` в `backend/` (без БД) |
| | `build_deploy` | образ `ghcr.io/igor-526/moneyhelper-backend` (`linux/amd64`, `linux/arm64`, теги `latest` и SHA), `helm upgrade --install moneyhelper-backend backend/.helm` |
| [frontend.yml](../../.github/workflows/frontend.yml) | `test` | `npm install`, `make lint`, `make test` в `frontend/` |
| | `build_deploy` | образ `ghcr.io/igor-526/moneyhelper-frontend` с `VITE_API_URL` из секрета, `helm upgrade --install moneyhelper-frontend frontend/.helm` |

Helm-релизы ставятся в namespace `moneyhelper` с `imageTag` = SHA коммита и `--wait`. Секреты репозитория:
`KUBE_CONFIG` (kubeconfig в base64) и `VITE_API_URL`; публикация образов — через `GITHUB_TOKEN`.

Worker распознавания `expense-preview-worker` в Helm и Compose запускается с `--concurrency=2` и
`--max-tasks-per-child=20`. Режим изображения задаёт секрет `AI_EXPENSE_IMAGE_MODE`: в боевом контуре
`url` (предподписанная ссылка S3), локально `inline`, потому что адреса MinIO недоступны провайдеру модели.
