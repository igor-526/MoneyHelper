from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from core.entities import Category, CategoryType, Currency, Transaction, TransactionLeg, Wallet, Workspace
from depends.auth import get_current_user
from depends.repositories import (
    get_category_repository,
    get_currency_repository,
    get_fixed_rate_repository,
    get_icon_repository,
    get_transaction_repository,
    get_wallet_repository,
    get_workspace_repository,
)
from main import create_app
from tests.fakes import (
    InMemoryCategoryRepository,
    InMemoryCurrencyRepository,
    InMemoryFixedRateRepository,
    InMemoryIconRepository,
    InMemoryTransactionRepository,
    InMemoryWalletRepository,
    InMemoryWorkspaceRepository,
)

DATE_FROM = "2026-01-01T00:00:00"
DATE_TO = "2026-01-31T00:00:00"
IN_RANGE = datetime(2026, 1, 15)


class Environment:
    """Воркспейс в RUB с кошельками в RUB и CNY; пополнение CNY-кошелька: 1000 RUB / 100 CNY (курс 10)."""

    def __init__(self, *, authenticated: bool = True) -> None:
        self.categories = InMemoryCategoryRepository()
        self.currencies = InMemoryCurrencyRepository()
        self.icons = InMemoryIconRepository()
        self.wallets = InMemoryWalletRepository()
        self.fixed_rates = InMemoryFixedRateRepository(self.wallets)
        self.workspaces = InMemoryWorkspaceRepository()
        self.transactions = InMemoryTransactionRepository(self.categories)
        self.user_id = uuid4()
        self.workspace_id = uuid4()
        self.rub = Currency(id=uuid4(), code="RUB", name="RUB", decimal_places=2)
        self.cny = Currency(id=uuid4(), code="CNY", name="CNY", decimal_places=2)
        self.usd = Currency(id=uuid4(), code="USD", name="USD", decimal_places=2)
        self.workspaces.seed(
            Workspace(
                id=self.workspace_id, user_id=self.user_id, created_at=IN_RANGE, name="Т", currency_id=self.rub.id
            )
        )
        app = create_app()
        app.dependency_overrides[get_category_repository] = lambda: self.categories
        app.dependency_overrides[get_currency_repository] = lambda: self.currencies
        app.dependency_overrides[get_fixed_rate_repository] = lambda: self.fixed_rates
        app.dependency_overrides[get_icon_repository] = lambda: self.icons
        app.dependency_overrides[get_transaction_repository] = lambda: self.transactions
        app.dependency_overrides[get_wallet_repository] = lambda: self.wallets
        app.dependency_overrides[get_workspace_repository] = lambda: self.workspaces
        if authenticated:
            app.dependency_overrides[get_current_user] = lambda: self.user_id
        self.client = TestClient(app)

    async def setup(self) -> None:
        await self.currencies.upsert_many([self.rub, self.cny, self.usd])
        self.rub_wallet = await self.make_wallet(self.rub)
        self.cny_wallet = await self.make_wallet(self.cny)
        self.income = await self.make_category(CategoryType.INCOME)
        self.expense = await self.make_category(CategoryType.EXPENSE)

    async def make_wallet(self, currency: Currency) -> UUID:
        wallet = Wallet(
            id=uuid4(),
            workspace_id=self.workspace_id,
            name="К",
            icon="wallet",
            currency_id=currency.id,
            created_at=IN_RANGE,
        )
        return (await self.wallets.add(wallet)).id

    async def make_category(self, type: CategoryType, *, parent_id: UUID | None = None) -> UUID:
        category = Category(
            id=uuid4(),
            workspace_id=self.workspace_id,
            type=type,
            name=f"К {uuid4()}",
            icon="wallet",
            parent_id=parent_id,
            created_at=IN_RANGE,
        )
        return (await self.categories.add(category)).id

    async def add_operation(
        self,
        wallet_id: UUID,
        category_id: UUID,
        legs: dict[UUID, str],
        occurred_at: datetime = IN_RANGE,
        linked_expense_id: UUID | None = None,
        tags: tuple[str, ...] = (),
    ) -> UUID:
        transaction = await self.transactions.add(
            Transaction(
                id=uuid4(),
                workspace_id=self.workspace_id,
                wallet_id=wallet_id,
                category_id=category_id,
                legs=tuple(TransactionLeg(currency_id=c, amount=Decimal(a)) for c, a in legs.items()),
                occurred_at=occurred_at,
                linked_expense_id=linked_expense_id,
                tags=tags,
                created_at=occurred_at,
            )
        )
        return transaction.id

    async def topup_cny(self) -> None:
        await self.add_operation(self.cny_wallet, self.income, {self.rub.id: "1000", self.cny.id: "100"})

    def get(self, group_by: str = "wallet", **params: str) -> Any:
        query: dict[str, str] = {"date_from": DATE_FROM, "date_to": DATE_TO, "group_by": group_by, **params}
        return self.client.get(f"/api/workspaces/{self.workspace_id}/analytics", params=query)


async def test_default_display_currency_is_workspace_currency() -> None:
    env = Environment()
    await env.setup()
    await env.topup_cny()
    await env.add_operation(env.cny_wallet, env.expense, {env.cny.id: "30"})

    response = env.get()

    assert response.status_code == 200
    body = response.json()
    assert body["display_currency_id"] == str(env.rub.id)
    assert body["unconverted_currencies"] == []
    assert body["buckets"] == [{"group_key": str(env.cny_wallet), "income": "1000.00", "expense": "300.00"}]


async def test_exchange_rate_history_returns_daily_points() -> None:
    env = Environment()
    await env.setup()
    await env.add_operation(env.cny_wallet, env.expense, {env.cny.id: "1"}, datetime(2026, 1, 15, 10))
    await env.add_operation(
        env.cny_wallet,
        env.income,
        {env.rub.id: "100", env.cny.id: "10"},
        datetime(2026, 1, 15, 9),
    )
    await env.add_operation(
        env.cny_wallet,
        env.income,
        {env.rub.id: "140", env.cny.id: "10"},
        datetime(2026, 1, 15, 18),
    )

    response = env.client.get(
        f"/api/workspaces/{env.workspace_id}/analytics/rates", params={"currency_id": str(env.cny.id)}
    )

    assert response.status_code == 200
    assert response.json() == {
        "base_currency_id": str(env.cny.id),
        "quote_currency_id": str(env.rub.id),
        "points": [{"date": "2026-01-15", "rate": "12.0000000000"}],
        "wallet_points": {str(env.cny_wallet): [{"date": "2026-01-15", "rate": "12.0000000000"}]},
    }


async def test_exchange_rate_history_validates_currency_and_range() -> None:
    env = Environment()
    await env.setup()
    url = f"/api/workspaces/{env.workspace_id}/analytics/rates"

    assert env.client.get(url, params={"currency_id": str(env.rub.id)}).status_code == 400
    assert env.client.get(url, params={"currency_id": str(env.usd.id)}).status_code == 400
    inverted = env.client.get(
        url,
        params={"currency_id": str(env.cny.id), "date_from": DATE_TO, "date_to": DATE_FROM},
    )
    aware = env.client.get(
        url,
        params={"currency_id": str(env.cny.id), "date_from": "2026-01-01T00:00:00Z"},
    )

    assert inverted.status_code == 400
    assert aware.status_code == 400


async def test_wallet_currency_is_allowed_as_display_currency() -> None:
    env = Environment()
    await env.setup()
    await env.topup_cny()

    response = env.get(display_currency=str(env.cny.id))

    assert response.status_code == 200
    body = response.json()
    assert body["display_currency_id"] == str(env.cny.id)
    assert body["buckets"][0]["income"] == "100.00"


async def test_unrelated_display_currency_is_rejected() -> None:
    env = Environment()
    await env.setup()

    assert env.get(display_currency=str(env.usd.id)).status_code == 400
    assert env.get(display_currency=str(uuid4())).status_code == 400


async def test_unconverted_currency_does_not_fail_request() -> None:
    env = Environment()
    await env.setup()
    await env.add_operation(env.cny_wallet, env.expense, {env.cny.id: "30"})
    await env.add_operation(env.rub_wallet, env.expense, {env.rub.id: "5"})

    response = env.get()

    assert response.status_code == 200
    body = response.json()
    assert body["unconverted_currencies"] == [str(env.cny.id)]
    assert [bucket["group_key"] for bucket in body["buckets"]] == [str(env.rub_wallet)]


async def test_group_by_category_and_currency() -> None:
    env = Environment()
    await env.setup()
    await env.topup_cny()
    await env.add_operation(env.rub_wallet, env.expense, {env.rub.id: "30"})

    by_category = env.get("category").json()["buckets"]
    by_currency = env.get("currency").json()["buckets"]

    assert {bucket["group_key"] for bucket in by_category} == {str(env.income), str(env.expense)}
    assert {bucket["group_key"] for bucket in by_currency} == {str(env.rub.id), str(env.cny.id)}


async def test_filters_wallet_category_currency_type() -> None:
    env = Environment()
    await env.setup()
    await env.topup_cny()
    await env.add_operation(env.rub_wallet, env.expense, {env.rub.id: "30"})

    def keys(**params: str) -> set[str]:
        return {bucket["group_key"] for bucket in env.get(**params).json()["buckets"]}

    assert keys(wallet_id=str(env.rub_wallet)) == {str(env.rub_wallet)}
    assert keys(category_id=str(env.income)) == {str(env.cny_wallet)}
    assert keys(currency_id=str(env.cny.id)) == {str(env.cny_wallet)}
    assert keys(type="expense") == {str(env.rub_wallet)}


async def test_inverted_range_rejected() -> None:
    env = Environment()
    await env.setup()
    url = f"/api/workspaces/{env.workspace_id}/analytics"

    inverted = env.client.get(url, params={"date_from": DATE_TO, "date_to": DATE_FROM, "group_by": "wallet"})

    assert inverted.status_code == 400


async def test_missing_dates_mean_all_time() -> None:
    env = Environment()
    await env.setup()
    await env.topup_cny()
    await env.add_operation(env.cny_wallet, env.expense, {env.cny.id: "30"})
    url = f"/api/workspaces/{env.workspace_id}/analytics"

    for params in ({"group_by": "wallet"}, {"date_to": DATE_TO, "group_by": "wallet"}):
        response = env.client.get(url, params=params)

        assert response.status_code == 200
        assert response.json()["buckets"][0]["expense"] == "300.00"


async def test_foreign_workspace_returns_404() -> None:
    env = Environment()
    await env.setup()

    response = env.client.get(
        f"/api/workspaces/{uuid4()}/analytics",
        params={"date_from": DATE_FROM, "date_to": DATE_TO, "group_by": "wallet"},
    )

    assert response.status_code == 404


async def test_other_workspace_data_is_excluded() -> None:
    env = Environment()
    await env.setup()
    other_workspace_id = uuid4()
    env.workspaces.seed(
        Workspace(id=other_workspace_id, user_id=env.user_id, created_at=IN_RANGE, name="Д", currency_id=env.rub.id)
    )
    other_wallet = Wallet(
        id=uuid4(),
        workspace_id=other_workspace_id,
        name="К",
        icon="wallet",
        currency_id=env.cny.id,
        created_at=IN_RANGE,
    )
    await env.wallets.add(other_wallet)
    other_income = await env.categories.add(
        Category(
            id=uuid4(),
            workspace_id=other_workspace_id,
            type=CategoryType.INCOME,
            name="Д",
            icon="wallet",
            created_at=IN_RANGE,
        )
    )
    await env.transactions.add(
        Transaction(
            id=uuid4(),
            workspace_id=other_workspace_id,
            wallet_id=other_wallet.id,
            category_id=other_income.id,
            legs=(
                TransactionLeg(currency_id=env.rub.id, amount=Decimal("1000")),
                TransactionLeg(currency_id=env.cny.id, amount=Decimal("100")),
            ),
            occurred_at=IN_RANGE,
            created_at=IN_RANGE,
        )
    )
    await env.add_operation(env.cny_wallet, env.expense, {env.cny.id: "30"})

    body = env.get().json()

    assert body["buckets"] == []
    assert body["unconverted_currencies"] == [str(env.cny.id)]


async def test_requires_authentication() -> None:
    env = Environment(authenticated=False)
    await env.setup()

    assert env.get().status_code == 401


async def test_groups_by_local_day_and_rejects_timezone() -> None:
    env = Environment()
    await env.setup()
    await env.add_operation(env.rub_wallet, env.expense, {env.rub.id: "10"})

    utc_body = env.get("day", type="expense").json()
    assert [bucket["group_key"] for bucket in utc_body["buckets"]] == ["2026-01-15"]
    assert env.get("day", timezone="Asia/Tokyo").status_code == 400


async def test_filters_by_wallet_ids_and_category_ids_with_backward_compatibility() -> None:
    env = Environment()
    await env.setup()
    rub_wallet_2 = await env.make_wallet(env.rub)
    rub_wallet_3 = await env.make_wallet(env.rub)
    child_expense = await env.make_category(CategoryType.EXPENSE, parent_id=env.expense)
    other_expense = await env.make_category(CategoryType.EXPENSE)

    await env.add_operation(env.rub_wallet, env.expense, {env.rub.id: "10"})
    await env.add_operation(rub_wallet_2, other_expense, {env.rub.id: "20"})
    await env.add_operation(env.rub_wallet, child_expense, {env.rub.id: "30"})
    await env.add_operation(rub_wallet_3, env.expense, {env.rub.id: "40"})

    response = env.get(
        "category",
        wallet_ids=f"{env.rub_wallet},{rub_wallet_2}",
        category_ids=f"{env.expense},{other_expense}",
    )

    assert response.status_code == 200
    assert {b["group_key"]: b["expense"] for b in response.json()["buckets"]} == {
        str(env.expense): "10.00",
        str(other_expense): "20.00",
    }

    combined = env.get(
        "category",
        wallet_id=str(env.rub_wallet),
        wallet_ids=f"{env.rub_wallet},{rub_wallet_2}",
        category_id=str(env.expense),
    )
    assert combined.status_code == 200
    assert {b["group_key"]: b["expense"] for b in combined.json()["buckets"]} == {
        str(env.expense): "10.00",
    }


async def test_empty_wallet_ids_or_category_ids_returns_empty_buckets() -> None:
    env = Environment()
    await env.setup()
    await env.add_operation(env.cny_wallet, env.expense, {env.cny.id: "30"})
    await env.add_operation(env.rub_wallet, env.expense, {env.rub.id: "10"})

    for params in ({"wallet_ids": ""}, {"category_ids": ""}):
        response = env.get("category", **params)
        assert response.status_code == 200
        body = response.json()
        assert body["buckets"] == []
        assert body["unconverted_currencies"] == []


async def test_invalid_uuid_in_wallet_ids_or_category_ids_returns_400() -> None:
    env = Environment()
    await env.setup()

    for params in (
        {"wallet_ids": "not-a-uuid"},
        {"wallet_ids": f"{env.rub_wallet},invalid"},
        {"category_ids": "not-a-uuid"},
    ):
        response = env.get("category", **params)
        assert response.status_code == 400
        assert "detail" in response.json()


async def test_multi_filters_do_not_affect_average_rate() -> None:
    env = Environment()
    await env.setup()
    other_cny_wallet = await env.make_wallet(env.cny)
    other_expense = await env.make_category(CategoryType.EXPENSE)
    await env.topup_cny()
    await env.add_operation(other_cny_wallet, other_expense, {env.cny.id: "15"})

    response = env.get(
        "category",
        wallet_ids=str(other_cny_wallet),
        category_ids=str(other_expense),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["unconverted_currencies"] == []
    assert body["buckets"] == [{"group_key": str(other_expense), "income": "0.00", "expense": "150.00"}]


async def test_income_analytics_excludes_linked_and_rate_only_topups() -> None:
    env = Environment()
    await env.setup()
    auto_income = await env.make_category(CategoryType.INCOME)
    rate_only_wallet = await env.make_wallet(env.rub)

    await env.add_operation(env.rub_wallet, env.income, {env.rub.id: "500"})
    expense_id = await env.add_operation(env.rub_wallet, env.expense, {env.rub.id: "120"})
    await env.add_operation(
        env.rub_wallet,
        auto_income,
        {env.rub.id: "120"},
        linked_expense_id=expense_id,
    )
    await env.add_operation(rate_only_wallet, auto_income, {env.rub.id: "700"})
    await env.transactions.retain_topups_as_rate_only(env.workspace_id, {rate_only_wallet})

    response = env.get("category", type="income")

    assert response.status_code == 200
    assert response.json()["buckets"] == [{"group_key": str(env.income), "income": "500.00", "expense": "0.00"}]


async def test_analytics_tag_filters_preserve_conversion_rate_and_validate() -> None:
    env = Environment()
    await env.setup()
    # Пополнение CNY без тегов (курс 10)
    await env.topup_cny()
    # Расход CNY с тегом "кафе": 20 CNY -> 200 RUB
    await env.add_operation(env.cny_wallet, env.expense, {env.cny.id: "20"}, tags=("кафе",))
    # Расход RUB без тегов: 50 RUB
    await env.add_operation(env.rub_wallet, env.expense, {env.rub.id: "50"})
    # Ручное пополнение RUB без тегов: 100 RUB + связанное автопополнение без тегов
    await env.add_operation(env.rub_wallet, env.income, {env.rub.id: "100"})
    exp_id = await env.add_operation(env.rub_wallet, env.expense, {env.rub.id: "30"}, tags=("такси",))
    await env.add_operation(env.rub_wallet, env.income, {env.rub.id: "30"}, linked_expense_id=exp_id)

    # Расход с тегом "кафе" конвертируется по общему курсу воркспейса
    resp = env.get("category", type="expense", tags="Кафе")
    assert resp.status_code == 200
    assert resp.json()["unconverted_currencies"] == []
    assert resp.json()["buckets"] == [{"group_key": str(env.expense), "income": "0.00", "expense": "200.00"}]

    # Доходы без тегов: 100 RUB + 1000 RUB (пополнение CNY), автопополнение исключено
    untagged = env.get("day", type="income", untagged="true")
    assert untagged.status_code == 200
    assert untagged.json()["buckets"] == [{"group_key": "2026-01-15", "income": "1100.00", "expense": "0.00"}]

    # Тег ИЛИ без тегов
    combined = env.get("category", type="expense", tags="кафе", untagged="true")
    assert combined.status_code == 200
    assert combined.json()["buckets"] == [{"group_key": str(env.expense), "income": "0.00", "expense": "250.00"}]

    # Пустой выбор -> 200 с пустыми buckets и unconverted_currencies
    empty = env.get("wallet", tags="")
    assert empty.status_code == 200
    assert empty.json()["buckets"] == []
    assert empty.json()["unconverted_currencies"] == []

    # Невалидный тег -> 400, чужой воркспейс -> 404
    assert env.get("category", tags="#поездка").status_code == 400
    other = env.client.get(
        f"/api/workspaces/{uuid4()}/analytics",
        params={"date_from": DATE_FROM, "date_to": DATE_TO, "group_by": "category", "tags": "кафе"},
    )
    assert other.status_code == 404
