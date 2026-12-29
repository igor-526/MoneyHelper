from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.entities import CategoryType, ExpensePositionUnit, ProductGroup
from core.schemas import TagFilter
from core.schemas.api import ExpensePositionInput
from models import products
from repositories import ExpensePositionRepository, ProductGroupRepository, TransactionRepository
from tests.infrastructure.test_expense_service import Environment

pytestmark = pytest.mark.infrastructure

DAY = datetime(2026, 1, 15, 12, 0)
DATE_FROM = datetime(2026, 1, 1)
DATE_TO = datetime(2026, 1, 31, 23, 59, 59)


def _milk(amount: str, quantity: str) -> ExpensePositionInput:
    return ExpensePositionInput(
        name="Молоко", quantity=Decimal(quantity), unit=ExpensePositionUnit.LITRE, amount=Decimal(amount)
    )


async def _product_id(session: AsyncSession, workspace_id: UUID, name: str) -> UUID:
    query = select(products.c.id).where(products.c.workspace_id == workspace_id, products.c.name == name)
    return (await session.execute(query)).scalar_one()


async def _group(session: AsyncSession, workspace_id: UUID, name: str) -> ProductGroup:
    return await ProductGroupRepository(session).add(
        ProductGroup(workspace_id=workspace_id, name=name, created_at=datetime.now(UTC))
    )


async def test_group_tree_lists_nested_products_once(db_session: AsyncSession) -> None:
    env = Environment(db_session)
    await env.setup()
    await env.service.create_transaction(
        env.workspace.id,
        wallet_id=env.rub_wallet.id,
        category_id=env.expense.id,
        amount=Decimal("10"),
        occurred_at=DAY,
        positions=[_milk("10", "1")],
    )
    milk_id = await _product_id(db_session, env.workspace.id, "Молоко")
    dairy = await _group(db_session, env.workspace.id, "Молочное")
    drinks = await _group(db_session, env.workspace.id, "Напитки")
    breakfast = await _group(db_session, env.workspace.id, "Завтрак")
    groups = ProductGroupRepository(db_session)
    await groups.add_links([dairy.id], [], [drinks.id])
    await groups.add_links([drinks.id, breakfast.id], [milk_id], [])

    selected = await groups.list_product_ids_in_groups(env.workspace.id, [dairy.id, breakfast.id])
    descendants = await groups.list_descendant_ids([dairy.id])

    assert selected == {milk_id}
    assert descendants == {drinks.id}


async def test_position_aggregates_match_analytics_expense_filters(db_session: AsyncSession) -> None:
    env = Environment(db_session)
    await env.setup()
    other = await env.category(env.workspace, CategoryType.EXPENSE)
    await env.service.create_transaction(
        env.workspace.id,
        wallet_id=env.rub_wallet.id,
        category_id=env.expense.id,
        amount=Decimal("10"),
        occurred_at=DAY,
        tags=["кафе"],
        positions=[_milk("10", "1")],
    )
    await env.service.create_transaction(
        env.workspace.id,
        wallet_id=env.cny_wallet.id,
        category_id=env.expense.id,
        amount=Decimal("20"),
        occurred_at=DAY,
        tags=["кафе"],
        positions=[_milk("20", "2")],
    )
    await env.service.create_transaction(
        env.workspace.id,
        wallet_id=env.rub_wallet.id,
        category_id=other.id,
        amount=Decimal("30"),
        occurred_at=DAY,
        tags=["кафе"],
        positions=[_milk("30", "3")],
    )
    await env.service.create_transaction(
        env.workspace.id,
        wallet_id=env.rub_wallet.id,
        category_id=env.expense.id,
        amount=Decimal("40"),
        occurred_at=DAY,
        tags=["еда"],
        positions=[_milk("40", "4")],
    )
    await env.service.create_transaction(
        env.workspace.id,
        wallet_id=env.rub_wallet.id,
        category_id=env.expense.id,
        amount=Decimal("50"),
        occurred_at=DAY,
        tags=["кафе"],
        exclude_from_analytics=True,
        positions=[_milk("50", "5")],
    )
    await env.service.create_transaction(
        env.workspace.id,
        wallet_id=env.rub_wallet.id,
        category_id=env.expense.id,
        amount=Decimal("60"),
        occurred_at=datetime(2026, 2, 1, 12, 0),
        tags=["кафе"],
        positions=[_milk("60", "6")],
    )
    milk_id = await _product_id(db_session, env.workspace.id, "Молоко")
    tag_filter = TagFilter.from_query(["кафе"], False)
    wallet_ids = [env.rub_wallet.id]
    category_ids = [env.expense.id]
    legs = await TransactionRepository(db_session).list_legs_for_analytics(
        env.workspace.id,
        date_from=DATE_FROM,
        date_to=DATE_TO,
        wallet_id=None,
        category_id=None,
        currency_id=None,
        type=CategoryType.EXPENSE,
        wallet_ids=wallet_ids,
        category_ids=category_ids,
        include_excluded=False,
        tag_filter=tag_filter,
    )
    rows = await ExpensePositionRepository(db_session).aggregate_for_analytics(
        env.workspace.id,
        [milk_id],
        date_from=DATE_FROM,
        date_to=DATE_TO,
        wallet_ids=wallet_ids,
        category_ids=category_ids,
        include_excluded=False,
        tag_filter=tag_filter,
    )
    included = await ExpensePositionRepository(db_session).aggregate_for_analytics(
        env.workspace.id,
        [milk_id],
        date_from=DATE_FROM,
        date_to=DATE_TO,
        wallet_ids=wallet_ids,
        category_ids=category_ids,
        include_excluded=True,
        tag_filter=tag_filter,
    )

    assert [leg.amount for leg in legs] == [Decimal("10.00000000")]
    assert len(rows) == 1
    assert rows[0].amount == Decimal("10.00000000")
    assert rows[0].quantity == Decimal("1.00000000")
    assert rows[0].position_count == 1
    assert len(included) == 1
    assert included[0].amount == Decimal("60.00000000")
    assert included[0].quantity == Decimal("6.00000000")
    assert included[0].position_count == 2


async def test_empty_product_ids_return_no_aggregates(db_session: AsyncSession) -> None:
    env = Environment(db_session)
    await env.setup()
    rows = await ExpensePositionRepository(db_session).aggregate_for_analytics(
        env.workspace.id, [], date_from=None, date_to=None
    )
    assert rows == []
