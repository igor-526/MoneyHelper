import asyncio
from datetime import UTC, datetime
from uuid import uuid4

import asyncpg
import pytest
from alembic import command

from tests.infrastructure.database import alembic_config, run_sql, upgrade_to_head

pytestmark = pytest.mark.infrastructure


def test_operation_tags_migration_upgrade_downgrade_and_preserves_data(prepared_database: None) -> None:
    command.downgrade(alembic_config(), "20261210_0022")
    user_id = uuid4()
    currency_id = uuid4()
    workspace_id = uuid4()
    wallet_id = uuid4()
    category_id = uuid4()
    tx_id = uuid4()
    rate_only_id = uuid4()
    now = datetime.now(UTC)
    occurred = datetime(2026, 1, 15, 12, 0)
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
                    (currency_id, f"T{uuid4().hex[:8].upper()}"),
                ),
                (
                    "INSERT INTO workspaces (id, user_id, name, currency_id, created_at) "
                    "VALUES ($1, $2, 'QA', $3, $4)",
                    (workspace_id, user_id, currency_id, now),
                ),
                (
                    "INSERT INTO wallets (id, user_id, base_currency_id, name, icon, currency_id, created_at) "
                    "VALUES ($1, $2, $3, 'W', 'wallet', $3, $4)",
                    (wallet_id, user_id, currency_id, now),
                ),
                (
                    "INSERT INTO workspace_wallets (workspace_id, wallet_id) VALUES ($1, $2)",
                    (workspace_id, wallet_id),
                ),
                (
                    "INSERT INTO categories (id, workspace_id, type, name, icon, created_at) "
                    "VALUES ($1, $2, 'expense', 'Еда', 'wallet', $3)",
                    (category_id, workspace_id, now),
                ),
                (
                    "INSERT INTO transactions (id, workspace_id, wallet_id, category_id, occurred_at, "
                    "exclude_from_analytics, is_rate_only, created_at) "
                    "VALUES ($1, $2, $3, $4, $5, FALSE, FALSE, $6)",
                    (tx_id, workspace_id, wallet_id, category_id, occurred, now),
                ),
                (
                    "INSERT INTO transactions (id, workspace_id, wallet_id, category_id, occurred_at, "
                    "exclude_from_analytics, is_rate_only, created_at) "
                    "VALUES ($1, NULL, $2, NULL, $3, FALSE, TRUE, $4)",
                    (rate_only_id, wallet_id, occurred, now),
                ),
            )
        )

        # upgrade head добавляет столбец tags='{}', check constraint и GIN-индекс без потери данных
        command.upgrade(alembic_config(), "head")
        rows, indexes, constraints = asyncio.run(
            run_sql(
                ("SELECT id, tags FROM transactions WHERE id = ANY($1::uuid[])", ([tx_id, rate_only_id],)),
                (
                    "SELECT indexname, indexdef FROM pg_indexes "
                    "WHERE tablename = 'transactions' AND indexname = 'ix_transactions_tags'",
                    (),
                ),
                (
                    "SELECT conname FROM pg_constraint WHERE conname = 'ck_transactions_rate_only_no_tags'",
                    (),
                ),
            )
        )
        assert {row["id"]: list(row["tags"]) for row in rows} == {tx_id: [], rate_only_id: []}
        assert len(indexes) == 1 and "USING gin" in indexes[0]["indexdef"]
        assert len(constraints) == 1

        # Ограничение не даёт записать теги в is_rate_only запись
        with pytest.raises(asyncpg.CheckViolationError):
            asyncio.run(
                run_sql(
                    ("UPDATE transactions SET tags = ARRAY['bad'] WHERE id = $1", (rate_only_id,)),
                )
            )

        # downgrade -1 чисто откатывает индекс, constraint и столбец, сохраняя операции
        command.downgrade(alembic_config(), "-1")
        columns, kept = asyncio.run(
            run_sql(
                (
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'transactions' AND column_name = 'tags'",
                    (),
                ),
                ("SELECT id FROM transactions WHERE id = ANY($1::uuid[])", ([tx_id, rate_only_id],)),
            )
        )
        assert columns == []
        assert {row["id"] for row in kept} == {tx_id, rate_only_id}

        # Повторный upgrade head проходит успешно
        command.upgrade(alembic_config(), "head")
    finally:
        upgrade_to_head()
        asyncio.run(
            run_sql(
                ("DELETE FROM users WHERE id=$1", (user_id,)),
                ("DELETE FROM currencies WHERE id=$1", (currency_id,)),
            )
        )
