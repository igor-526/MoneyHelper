import asyncio
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from alembic import command
from sqlalchemy.exc import DBAPIError

from tests.infrastructure.database import alembic_config, run_sql, upgrade_to_head


def test_existing_photo_jobs_and_qr_downgrade_guard(prepared_database: None) -> None:
    previous = "20261228_0027"
    user, currency, workspace, regular, refining = (uuid4() for _ in range(5))
    created_at = datetime(2026, 12, 20, tzinfo=UTC)
    refined_at = datetime(2026, 12, 28, tzinfo=UTC)
    command.downgrade(alembic_config(), previous)
    try:
        asyncio.run(
            run_sql(
                (
                    "INSERT INTO users (id, email, password_hash, token_version, created_at) "
                    "VALUES ($1, $2, 'x', 0, $3)",
                    (user, f"{user}@example.com", created_at),
                ),
                (
                    "INSERT INTO currencies (id, code, name, decimal_places) VALUES ($1, $2, 'Тест', 2)",
                    (currency, f"M{currency.hex[:7].upper()}"),
                ),
                (
                    "INSERT INTO workspaces (id, user_id, name, currency_id, created_at) VALUES ($1, $2, 'W', $3, $4)",
                    (workspace, user, currency, created_at),
                ),
                (
                    "INSERT INTO expense_preview_jobs "
                    "(id, workspace_id, user_id, idempotency_key, fingerprint, status, created_at, "
                    "refine_comment, refine_requested_at) VALUES "
                    "($1, $3, $4, $1, 'a', 'queued', $5, NULL, NULL), "
                    "($2, $3, $4, $2, 'b', 'queued', $5, 'Уточнить', $6)",
                    (regular, refining, workspace, user, created_at, refined_at),
                ),
                (
                    "INSERT INTO expense_preview_job_inputs (job_id, snapshot) VALUES ($1, '{\"legacy\": true}')",
                    (regular,),
                ),
            )
        )
        upgrade_to_head()
        jobs, inputs = asyncio.run(
            run_sql(
                ("SELECT id, job_type, queued_at FROM expense_preview_jobs WHERE workspace_id = $1", (workspace,)),
                (
                    "SELECT snapshot->>'legacy' AS legacy, extracted FROM expense_preview_job_inputs "
                    "WHERE job_id = $1",
                    (regular,),
                ),
            )
        )
        assert {row["id"]: (row["job_type"], row["queued_at"]) for row in jobs} == {
            regular: ("photo", created_at),
            refining: ("photo", refined_at),
        }
        assert [(row["legacy"], row["extracted"]) for row in inputs] == [("true", None)]

        asyncio.run(run_sql(("UPDATE expense_preview_jobs SET job_type = 'qr' WHERE id = $1", (regular,))))
        with pytest.raises(DBAPIError, match="Удалите QR-задания перед откатом миграции"):
            command.downgrade(alembic_config(), previous)
    finally:
        asyncio.run(
            run_sql(
                ("DELETE FROM users WHERE id = $1", (user,)), ("DELETE FROM currencies WHERE id = $1", (currency,))
            )
        )
        upgrade_to_head()
