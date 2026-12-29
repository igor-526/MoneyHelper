from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from core.entities import (
    Category,
    CategoryType,
    Currency,
    ExpensePosition,
    Product,
    Transaction,
    TransactionLeg,
    Wallet,
    Workspace,
)
from depends.auth import get_current_user
from depends.repositories import (
    get_category_repository,
    get_currency_repository,
    get_expense_position_repository,
    get_product_group_repository,
    get_transaction_repository,
    get_wallet_repository,
    get_workspace_repository,
)
from main import create_app
from tests.fakes import (
    InMemoryCategoryRepository,
    InMemoryCurrencyRepository,
    InMemoryExpensePositionRepository,
    InMemoryProductCatalog,
    InMemoryProductGroupRepository,
    InMemoryTransactionRepository,
    InMemoryWalletRepository,
    InMemoryWorkspaceRepository,
)

IN_RANGE = datetime(2026, 1, 15)
CREATED = datetime(2026, 1, 1, tzinfo=UTC)


class Environment:
    def __init__(self, *, authenticated: bool = True) -> None:
        self.categories = InMemoryCategoryRepository()
        self.currencies = InMemoryCurrencyRepository()
        self.wallets = InMemoryWalletRepository()
        self.workspaces = InMemoryWorkspaceRepository()
        self.transactions = InMemoryTransactionRepository(self.categories)
        self.catalog = InMemoryProductCatalog()
        self.groups = InMemoryProductGroupRepository(self.catalog)
        self.positions = InMemoryExpensePositionRepository(self.transactions, self.categories, self.wallets)
        self.user_id = uuid4()
        self.workspace_id = uuid4()
        app = create_app()
        app.dependency_overrides[get_category_repository] = lambda: self.categories
        app.dependency_overrides[get_currency_repository] = lambda: self.currencies
        app.dependency_overrides[get_transaction_repository] = lambda: self.transactions
        app.dependency_overrides[get_wallet_repository] = lambda: self.wallets
        app.dependency_overrides[get_workspace_repository] = lambda: self.workspaces
        app.dependency_overrides[get_expense_position_repository] = lambda: self.positions
        app.dependency_overrides[get_product_group_repository] = lambda: self.groups
        if authenticated:
            app.dependency_overrides[get_current_user] = lambda: self.user_id
        self.client = TestClient(app)

    async def setup(self) -> None:
        self.rub = Currency(id=uuid4(), code="RUB", name="RUB", decimal_places=2)
        await self.currencies.upsert_many([self.rub])
        self.workspaces.seed(
            Workspace(
                id=self.workspace_id, user_id=self.user_id, created_at=IN_RANGE, name="Т", currency_id=self.rub.id
            )
        )
        self.wallet_id = (
            await self.wallets.add(
                Wallet(
                    id=uuid4(),
                    workspace_id=self.workspace_id,
                    name="К",
                    icon="wallet",
                    currency_id=self.rub.id,
                    created_at=IN_RANGE,
                )
            )
        ).id
        category = await self.categories.add(
            Category(
                id=uuid4(),
                workspace_id=self.workspace_id,
                type=CategoryType.EXPENSE,
                name="Еда",
                icon="wallet",
                created_at=IN_RANGE,
            )
        )
        self.category_id = category.id
        self.product = self.catalog.add_product(
            Product(id=uuid4(), workspace_id=self.workspace_id, name="Молоко", created_at=CREATED)
        )
        transaction = await self.transactions.add(
            Transaction(
                id=uuid4(),
                workspace_id=self.workspace_id,
                wallet_id=self.wallet_id,
                category_id=self.category_id,
                legs=(TransactionLeg(currency_id=self.rub.id, amount=Decimal("80")),),
                occurred_at=IN_RANGE,
                created_at=IN_RANGE,
            )
        )
        await self.positions.replace(
            transaction.id,
            {self.product.name: self.product.id},
            (),
            (ExpensePosition(name=self.product.name, quantity=Decimal("2"), unit="шт", amount=Decimal("80")),),
        )

    def get(self, **params: str) -> Response:
        query = {"product_ids": str(self.product.id), "mode": "sum", **params}
        return self.client.get(f"/api/workspaces/{self.workspace_id}/analytics/positions", params=query)


async def test_sum_and_price_endpoints() -> None:
    env = Environment()
    await env.setup()
    summed = env.get()
    assert summed.status_code == 200
    body = summed.json()
    assert body["mode"] == "sum"
    assert body["buckets"][0]["expense"] == "80.00"
    priced = env.get(mode="price")
    assert priced.status_code == 200
    assert priced.json()["points"][0]["price"] == "40.00"


async def test_empty_selection_and_auth() -> None:
    env = Environment()
    await env.setup()
    empty = env.client.get(f"/api/workspaces/{env.workspace_id}/analytics/positions")
    assert empty.status_code == 400
    anonymous = Environment(authenticated=False)
    await anonymous.setup()
    assert anonymous.get().status_code == 401
    foreign = env.client.get(
        f"/api/workspaces/{uuid4()}/analytics/positions", params={"product_ids": str(env.product.id)}
    )
    assert foreign.status_code == 404


async def test_missing_ids_are_returned() -> None:
    env = Environment()
    await env.setup()
    missing = uuid4()
    response = env.client.get(
        f"/api/workspaces/{env.workspace_id}/analytics/positions",
        params={"product_ids": f"{env.product.id},{missing}"},
    )
    assert response.status_code == 200
    assert str(missing) in response.json()["missing_ids"]


@pytest.mark.parametrize(
    "params",
    [
        {"product_ids": ""},
        {"product_ids": "not-a-uuid"},
        {"group_ids": "not-a-uuid"},
        {"mode": "average"},
        {"mode": "price", "unit_kind": "неизвестная"},
        {"date_from": "2026-01-01T00:00:00+03:00"},
        {"date_from": "2026-02-01T00:00:00", "date_to": "2026-01-01T00:00:00"},
        {"display_currency": str(uuid4())},
    ],
)
async def test_invalid_params_are_rejected(params: dict[str, str]) -> None:
    env = Environment()
    await env.setup()
    assert env.get(**params).status_code == 400
