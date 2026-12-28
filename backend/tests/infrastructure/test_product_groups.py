import asyncio
from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from alembic import command
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from core.entities import ProductGroup
from core.schemas.api import ExpensePositionInput
from core.services import ProductGroupService
from models import currencies, expense_positions, product_group_groups, products, users
from repositories import ExpensePositionRepository, ProductGroupRepository, ProductRepository
from tests.infrastructure.database import alembic_config, run_sql, upgrade_to_head
from tests.infrastructure.test_expense_service import Environment

pytestmark = pytest.mark.infrastructure


def test_product_migration_fills_duplicates_case_and_workspaces(prepared_database: None) -> None:
    command.downgrade(alembic_config(), "20261228_0026")
    user_id = uuid4()
    currency_id = uuid4()
    first_workspace = uuid4()
    second_workspace = uuid4()
    wallet_id = uuid4()
    first_category = uuid4()
    second_category = uuid4()
    first_tx = uuid4()
    second_tx = uuid4()
    third_tx = uuid4()
    now = datetime.now(UTC)
    occurred = datetime(2026, 1, 15, 12, 0)
    positions = [
        (uuid4(), first_tx, 0, "Молоко"),
        (uuid4(), first_tx, 1, "Молоко"),
        (uuid4(), second_tx, 0, "молоко"),
        (uuid4(), third_tx, 0, "Молоко"),
    ]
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
                    (currency_id, f"P{uuid4().hex[:8].upper()}"),
                ),
                (
                    "INSERT INTO workspaces (id, user_id, name, currency_id, created_at) "
                    "VALUES ($1, $2, 'A', $3, $4), ($5, $2, 'B', $3, $4)",
                    (first_workspace, user_id, currency_id, now, second_workspace),
                ),
                (
                    "INSERT INTO wallets (id, user_id, base_currency_id, name, icon, currency_id, created_at) "
                    "VALUES ($1, $2, $3, 'W', 'wallet', $3, $4)",
                    (wallet_id, user_id, currency_id, now),
                ),
                (
                    "INSERT INTO workspace_wallets (workspace_id, wallet_id) VALUES ($1, $2), ($3, $2)",
                    (first_workspace, wallet_id, second_workspace),
                ),
                (
                    "INSERT INTO categories (id, workspace_id, type, name, icon, created_at) "
                    "VALUES ($1, $2, 'expense', 'Еда', 'wallet', $3), ($4, $5, 'expense', 'Еда', 'wallet', $3)",
                    (first_category, first_workspace, now, second_category, second_workspace),
                ),
                (
                    "INSERT INTO transactions (id, workspace_id, wallet_id, category_id, occurred_at, "
                    "exclude_from_analytics, is_rate_only, created_at) "
                    "VALUES ($1, $2, $3, $4, $5, FALSE, FALSE, $6), ($7, $2, $3, $4, $5, FALSE, FALSE, $6), "
                    "($8, $9, $3, $10, $5, FALSE, FALSE, $6)",
                    (
                        first_tx,
                        first_workspace,
                        wallet_id,
                        first_category,
                        occurred,
                        now,
                        second_tx,
                        third_tx,
                        second_workspace,
                        second_category,
                    ),
                ),
                *(
                    (
                        "INSERT INTO expense_positions (id, transaction_id, ordinal, name, quantity, amount) "
                        "VALUES ($1, $2, $3, $4, 1, 10)",
                        position,
                    )
                    for position in positions
                ),
            )
        )

        command.upgrade(alembic_config(), "head")
        product_rows, position_rows = asyncio.run(
            run_sql(
                ("SELECT workspace_id, name FROM products ORDER BY workspace_id, name", ()),
                ("SELECT name, product_id FROM expense_positions WHERE product_id IS NOT NULL", ()),
            )
        )
        names = {(row["workspace_id"], row["name"]) for row in product_rows}
        assert names == {
            (first_workspace, "Молоко"),
            (first_workspace, "молоко"),
            (second_workspace, "Молоко"),
        }
        assert len(position_rows) == 4
        milk_ids = {row["product_id"] for row in position_rows if row["name"] == "Молоко"}
        assert len(milk_ids) == 2

        command.downgrade(alembic_config(), "20261228_0026")
        columns, kept, tables = asyncio.run(
            run_sql(
                (
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'expense_positions' AND column_name = 'product_id'",
                    (),
                ),
                ("SELECT name FROM expense_positions ORDER BY name", ()),
                (
                    "SELECT tablename FROM pg_tables WHERE tablename IN "
                    "('products', 'product_groups', 'product_group_groups', 'product_group_products')",
                    (),
                ),
            )
        )
        assert columns == []
        assert Counter(row["name"] for row in kept) == Counter({"Молоко": 3, "молоко": 1})
        assert tables == []
        command.upgrade(alembic_config(), "head")
    finally:
        upgrade_to_head()
        asyncio.run(
            run_sql(
                ("DELETE FROM users WHERE id=$1", (user_id,)),
                ("DELETE FROM currencies WHERE id=$1", (currency_id,)),
            )
        )


async def _cleanup(engine: AsyncEngine, env: Environment) -> None:
    async with engine.begin() as connection:
        await connection.execute(delete(users).where(users.c.id == env.user.id))
        await connection.execute(delete(currencies).where(currencies.c.id.in_([env.cny.id, env.rub.id])))


async def _commit_environment(engine: AsyncEngine) -> Environment:
    session = AsyncSession(engine, expire_on_commit=False)
    env = Environment(session)
    await env.setup()
    await session.commit()
    await session.close()
    return env


async def test_parallel_product_resolve_and_rollback(engine: AsyncEngine) -> None:
    env = await _commit_environment(engine)
    workspace_id = env.workspace.id

    async def resolve() -> UUID:
        async with engine.connect() as connection:
            transaction = await connection.begin()
            session = AsyncSession(bind=connection, expire_on_commit=False)
            product_id = (await ExpensePositionRepository(session).resolve_product_ids(workspace_id, ["Молоко"]))[
                "Молоко"
            ]
            await transaction.commit()
            await session.close()
            return product_id

    try:
        first, second = await asyncio.gather(resolve(), resolve())
        assert first == second

        async with engine.connect() as connection:
            transaction = await connection.begin()
            session = AsyncSession(bind=connection, expire_on_commit=False)
            await ExpensePositionRepository(session).resolve_product_ids(workspace_id, ["Сыр"])
            await transaction.rollback()
            await session.close()

        async with AsyncSession(engine) as session:
            names = set(
                (
                    await session.execute(select(products.c.name).where(products.c.workspace_id == workspace_id))
                ).scalars()
            )
            await session.close()
        assert names == {"Молоко"}
    finally:
        await _cleanup(engine, env)


async def test_create_root_group_does_not_insert_parent_link(db_session: AsyncSession) -> None:
    env = Environment(db_session)
    await env.setup()
    repository = ProductGroupRepository(db_session)
    created = await ProductGroupService(repository, ProductRepository(db_session)).create_group(
        env.workspace.id, name="Корневая", parent_ids=[]
    )
    await repository.add_links([], [], [created.id])
    await repository.add_links([], [uuid4()], [])

    count = (await db_session.execute(select(func.count()).select_from(product_group_groups))).scalar_one()

    assert count == 0
    assert created.parent_count == 0


async def test_product_stats_follow_analytics_visibility(db_session: AsyncSession) -> None:
    env = Environment(db_session)
    await env.setup()
    visible = await env.service.create_transaction(
        env.workspace.id,
        wallet_id=env.rub_wallet.id,
        category_id=env.expense.id,
        amount=Decimal("10"),
        occurred_at=datetime(2026, 1, 1),
        positions=[ExpensePositionInput(name="Молоко", quantity=Decimal("1"), amount=Decimal("10"))],
    )
    await env.service.create_transaction(
        env.workspace.id,
        wallet_id=env.rub_wallet.id,
        category_id=env.expense.id,
        amount=Decimal("20"),
        occurred_at=datetime(2026, 2, 1),
        exclude_from_analytics=True,
        positions=[ExpensePositionInput(name="Молоко", quantity=Decimal("2"), amount=Decimal("20"))],
    )
    items, total = await ProductRepository(db_session).list_products(
        env.workspace.id, search=None, ungrouped=True, group_id=None, limit=20, offset=0
    )
    assert total == 1
    assert items[0].name == "Молоко"
    assert items[0].purchase_count == 1
    assert items[0].last_amount == Decimal("10")
    assert items[0].last_currency_code == env.rub.code

    await env.service.delete_transaction(visible.id, env.workspace.id)
    remaining = (
        await db_session.execute(
            select(func.count()).select_from(expense_positions).where(expense_positions.c.name == "Молоко")
        )
    ).scalar_one()
    assert remaining == 1
    stats = await ProductRepository(db_session).get_stats(items[0].id, env.workspace.id)
    assert stats is not None
    assert stats.purchase_count == 0
    assert stats.last_amount is None


async def test_concurrent_opposite_group_links_do_not_cycle(engine: AsyncEngine) -> None:
    env = await _commit_environment(engine)
    workspace_id = env.workspace.id
    async with AsyncSession(engine, expire_on_commit=False) as session:
        groups = ProductGroupRepository(session)
        first = await groups.add(ProductGroup(workspace_id=workspace_id, name="A", created_at=datetime.now(UTC)))
        second = await groups.add(ProductGroup(workspace_id=workspace_id, name="B", created_at=datetime.now(UTC)))
        await session.commit()

    async def add(parent_id: UUID, child_id: UUID) -> str:
        async with engine.connect() as connection:
            transaction = await connection.begin()
            session = AsyncSession(bind=connection, expire_on_commit=False)
            repository = ProductGroupRepository(session)
            await repository.lock_workspace(workspace_id)
            cycle = await repository.find_cycle_name([parent_id], [child_id])
            if cycle is not None:
                await transaction.rollback()
                await session.close()
                return "conflict"
            await repository.add_links([parent_id], [], [child_id])
            await transaction.commit()
            await session.close()
            return "ok"

    try:
        results = await asyncio.gather(add(first.id, second.id), add(second.id, first.id))
        assert sorted(results) == ["conflict", "ok"]

        async with AsyncSession(engine) as session:
            links = (
                await session.execute(
                    select(product_group_groups.c.parent_id, product_group_groups.c.child_id).where(
                        product_group_groups.c.parent_id.in_([first.id, second.id])
                    )
                )
            ).all()
            await session.close()
        assert len(links) == 1
        assert {(row.parent_id, row.child_id) for row in links} != {(first.id, second.id), (second.id, first.id)}
    finally:
        await _cleanup(engine, env)
