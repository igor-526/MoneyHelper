from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from core.entities import Category, CategoryType, Transaction, TransactionLeg, Workspace
from tests.api.test_analytics import IN_RANGE, Environment

pytestmark = pytest.mark.smoke


async def test_category_analytics_returns_direct_amounts_with_workspace_isolation() -> None:
    env = Environment()
    await env.setup()
    foreign_workspace_id = uuid4()
    env.workspaces.seed(
        Workspace(
            id=foreign_workspace_id,
            user_id=uuid4(),
            name="Другой воркспейс",
            currency_id=env.rub.id,
            created_at=IN_RANGE,
        )
    )
    foreign_category = await env.categories.add(
        Category(
            id=uuid4(),
            workspace_id=foreign_workspace_id,
            type=CategoryType.EXPENSE,
            name="Покупки",
            icon="wallet",
            created_at=IN_RANGE,
        )
    )
    await env.transactions.add(
        Transaction(
            id=uuid4(),
            workspace_id=foreign_workspace_id,
            wallet_id=uuid4(),
            category_id=foreign_category.id,
            legs=(TransactionLeg(currency_id=env.rub.id, amount=Decimal("100")),),
            occurred_at=IN_RANGE,
            created_at=IN_RANGE,
        )
    )
    created = env.client.post(
        f"/api/workspaces/{env.workspace_id}/categories",
        json={"name": "Покупки", "type": "expense", "icon": "wallet", "parent_id": str(env.expense)},
    )
    assert created.status_code == 201
    assert created.json()["parent_id"] == str(env.expense)
    child_id = UUID(created.json()["id"])
    await env.add_operation(env.rub_wallet, env.expense, {env.rub.id: "10"})
    await env.add_operation(env.rub_wallet, child_id, {env.rub.id: "15"})
    await env.add_operation(env.rub_wallet, env.income, {env.rub.id: "20"})

    response = env.get(group_by="category", type="expense")
    assert response.status_code == 200
    assert {bucket["group_key"]: bucket["expense"] for bucket in response.json()["buckets"]} == {
        str(env.expense): "10.00",
        str(child_id): "15.00",
    }

    foreign_response = env.client.get(
        f"/api/workspaces/{foreign_workspace_id}/analytics", params={"group_by": "category", "type": "expense"}
    )
    assert foreign_response.status_code == 404


async def test_category_analytics_multi_filters_and_income_type() -> None:
    env = Environment()
    await env.setup()
    second_wallet = await env.make_wallet(env.rub)
    child_expense = await env.make_category(CategoryType.EXPENSE, parent_id=env.expense)
    other_expense = await env.make_category(CategoryType.EXPENSE)
    other_income = await env.make_category(CategoryType.INCOME)
    rate_only_wallet = await env.make_wallet(env.rub)

    await env.add_operation(env.rub_wallet, env.expense, {env.rub.id: "10"})
    await env.add_operation(second_wallet, other_expense, {env.rub.id: "25"})
    await env.add_operation(env.rub_wallet, child_expense, {env.rub.id: "35"})
    await env.add_operation(env.rub_wallet, env.income, {env.rub.id: "300"})
    expense_id = await env.add_operation(second_wallet, env.expense, {env.rub.id: "50"})
    await env.add_operation(second_wallet, other_income, {env.rub.id: "50"}, linked_expense_id=expense_id)
    await env.add_operation(rate_only_wallet, other_income, {env.rub.id: "800"})
    await env.transactions.retain_topups_as_rate_only(env.workspace_id, {rate_only_wallet})

    filtered = env.get(
        group_by="category",
        type="expense",
        wallet_ids=f"{env.rub_wallet},{second_wallet}",
        category_ids=f"{env.expense},{other_expense}",
    )
    assert filtered.status_code == 200
    assert {b["group_key"]: b["expense"] for b in filtered.json()["buckets"]} == {
        str(env.expense): "60.00",
        str(other_expense): "25.00",
    }

    empty_response = env.get(group_by="category", wallet_ids="")
    assert empty_response.status_code == 200
    assert empty_response.json()["buckets"] == []
    assert empty_response.json()["unconverted_currencies"] == []

    invalid_response = env.get(group_by="category", category_ids="not-a-uuid")
    assert invalid_response.status_code == 400
    assert "detail" in invalid_response.json()

    income_response = env.get(group_by="category", type="income")
    assert income_response.status_code == 200
    assert income_response.json()["buckets"] == [{"group_key": str(env.income), "income": "300.00", "expense": "0.00"}]
