import asyncio
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from alembic import command

from tests.infrastructure.database import alembic_config, run_sql, upgrade_to_head

pytestmark = pytest.mark.infrastructure


def test_s3_migration_is_schema_only_and_preserves_ready_results(prepared_database: None) -> None:
    command.downgrade(alembic_config(), "20261209_0021")
    user_id, currency_id, workspace_id = uuid4(), uuid4(), uuid4()
    job_ids = [uuid4(), uuid4(), uuid4()]
    now = datetime.now(UTC)
    try:
        asyncio.run(
            run_sql(
                (
                    "INSERT INTO users (id, email, password_hash, token_version, created_at) "
                    "VALUES ($1, $2, 'x', 0, $3)",
                    (user_id, f"{user_id}@example.com", now),
                ),
                (
                    "INSERT INTO currencies (id, code, name, decimal_places) VALUES ($1, $2, 'QA', 2)",
                    (currency_id, f"Q{uuid4().hex[:8].upper()}"),
                ),
                (
                    "INSERT INTO workspaces (id, user_id, name, currency_id, created_at) "
                    "VALUES ($1, $2, 'QA', $3, $4)",
                    (workspace_id, user_id, currency_id, now),
                ),
            )
        )
        for job_id, status in zip(job_ids, ["queued", "running", "succeeded"], strict=True):
            asyncio.run(
                run_sql(
                    (
                        "INSERT INTO expense_preview_jobs (id, workspace_id, user_id, idempotency_key, fingerprint, "
                        "status, created_at, result) "
                        "VALUES ($1, $2, $3, $4, 'qa', $5, $6, '{\"marker\":\"preserved\"}')",
                        (job_id, workspace_id, user_id, uuid4(), status, now),
                    ),
                    (
                        "INSERT INTO expense_preview_job_inputs (job_id, snapshot, images, media_types) "
                        "VALUES ($1, '{\"marker\":\"input\"}', ARRAY['\\x00'::bytea], ARRAY['image/png'])",
                        (job_id,),
                    ),
                    ("INSERT INTO expense_preview_outbox (job_id, next_attempt_at) VALUES ($1, $2)", (job_id, now)),
                )
            )
        command.upgrade(alembic_config(), "head")
        states, inputs, publications = asyncio.run(
            run_sql(
                (
                    "SELECT status, result->>'marker' AS marker FROM expense_preview_jobs WHERE workspace_id=$1",
                    (workspace_id,),
                ),
                (
                    "SELECT snapshot->>'marker' AS marker FROM expense_preview_job_inputs "
                    "WHERE job_id=ANY($1::uuid[])",
                    (job_ids,),
                ),
                ("SELECT job_id FROM expense_preview_outbox WHERE job_id=ANY($1::uuid[])", (job_ids,)),
            )
        )
        assert {row["status"] for row in states} == {"queued", "running", "succeeded"}
        assert all(row["marker"] == "preserved" for row in states)
        assert len(inputs) == len(publications) == 3
        assert all(row["marker"] == "input" for row in inputs)
        command.downgrade(alembic_config(), "20261209_0021")
        arrays, defaults = asyncio.run(
            run_sql(
                (
                    "SELECT images, media_types FROM expense_preview_job_inputs WHERE job_id=ANY($1::uuid[])",
                    (job_ids,),
                ),
                (
                    "SELECT column_default FROM information_schema.columns "
                    "WHERE table_name='expense_preview_job_inputs' "
                    "AND column_name IN ('images','media_types')",
                    (),
                ),
            )
        )
        assert len(arrays) == 3
        assert all(row["images"] == [] and row["media_types"] == [] for row in arrays)
        assert len(defaults) == 2 and all(row["column_default"] is None for row in defaults)
    finally:
        upgrade_to_head()
        asyncio.run(
            run_sql(
                ("DELETE FROM users WHERE id=$1", (user_id,)),
                ("DELETE FROM currencies WHERE id=$1", (currency_id,)),
            )
        )
