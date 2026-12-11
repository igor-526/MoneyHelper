from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from core.entities import Category, CategoryType, Currency, Transaction, TransactionLeg, Wallet, Workspace
from core.entities.fixed_rate import FixedRate
from depends.auth import get_current_user
from depends.category import get_category_repository
from depends.currency import get_currency_repository
from depends.fixed_rate import get_fixed_rate_repository
from depends.transaction import get_transaction_repository
from depends.wallet import get_wallet_repository
from depends.workspace import get_workspace_repository
from main import create_app
from tests.fakes import (
    InMemoryCategoryRepository,
    InMemoryCurrencyRepository,
    InMemoryTransactionRepository,
    InMemoryWalletRepository,
    InMemoryWorkspaceRepository,
)
from tests.fakes.fixed_rate_repository import InMemoryFixedRateRepository


class Environment:
    def __init__(self, *, authenticated: bool = True) -> None:
        self.categories = InMemoryCategoryRepository()
        self.currencies = InMemoryCurrencyRepository()
        self.wallets = InMemoryWalletRepository()
        self.transactions = InMemoryTransactionRepository(self.categories, self.wallets)
        self.wallets.bind(transactions=self.transactions)
        self.fixed_rates = InMemoryFixedRateRepository(self.wallets)
        self.workspaces = InMemoryWorkspaceRepository()
        self.user_id = uuid4()
        self.ws_a = uuid4()
        self.ws_b = uuid4()
        self.rub = Currency(id=uuid4(), code="RUB", name="RUB", decimal_places=2)
        self.cny = Currency(id=uuid4(), code="CNY", name="CNY", decimal_places=2)
        self.usdt = Currency(id=uuid4(), code="USDT", name="USDT", decimal_places=2)

        app = create_app()
        app.dependency_overrides[get_category_repository] = lambda: self.categories
        app.dependency_overrides[get_currency_repository] = lambda: self.currencies
        app.dependency_overrides[get_fixed_rate_repository] = lambda: self.fixed_rates
        app.dependency_overrides[get_transaction_repository] = lambda: self.transactions
        app.dependency_overrides[get_wallet_repository] = lambda: self.wallets
        app.dependency_overrides[get_workspace_repository] = lambda: self.workspaces
        if authenticated:
            app.dependency_overrides[get_current_user] = lambda: self.user_id
        self.client = TestClient(app)

    async def setup(self) -> None:
        await self.currencies.upsert_many([self.rub, self.cny, self.usdt])
        for ws_id, name in ((self.ws_a, "A"), (self.ws_b, "B")):
            self.workspaces.seed(
                Workspace(
                    id=ws_id,
                    user_id=self.user_id,
                    name=name,
                    currency_id=self.rub.id,
                    created_at=datetime(2026, 1, 1),
                )
            )
        self.inc_a = await self._cat(self.ws_a, CategoryType.INCOME)
        self.exp_a = await self._cat(self.ws_a, CategoryType.EXPENSE)
        self.inc_b = await self._cat(self.ws_b, CategoryType.INCOME)
        self.exp_b = await self._cat(self.ws_b, CategoryType.EXPENSE)
        self.cny_wallet = (
            await self.wallets.add(
                Wallet(
                    id=uuid4(),
                    workspace_id=self.ws_a,
                    name="CNY",
                    icon="wallet",
                    currency_id=self.cny.id,
                    created_at=datetime(2026, 1, 1),
                )
            )
        ).id
        await self.wallets.attach(self.cny_wallet, self.ws_b, auto_topup_category_id=None)

    async def _cat(self, workspace_id: UUID, kind: CategoryType) -> UUID:
        cat = await self.categories.add(
            Category(
                id=uuid4(),
                workspace_id=workspace_id,
                type=kind,
                name=f"Кат {uuid4()}",
                icon="wallet",
                created_at=datetime(2026, 1, 1),
            )
        )
        return cat.id

    async def add_expense(self, workspace_id: UUID, category_id: UUID, wallet_id: UUID, at: datetime) -> None:
        await self.transactions.add(
            Transaction(
                id=uuid4(),
                workspace_id=workspace_id,
                wallet_id=wallet_id,
                category_id=category_id,
                legs=(TransactionLeg(currency_id=self.cny.id, amount=Decimal("1")),),
                occurred_at=at,
                created_at=at,
            )
        )

    async def add_topup(
        self,
        workspace_id: UUID,
        category_id: UUID,
        wallet_id: UUID,
        wallet_currency_id: UUID,
        rub_amount: str,
        wallet_amount: str,
        at: datetime,
        *,
        tags: tuple[str, ...] = (),
    ) -> None:
        await self.transactions.add(
            Transaction(
                id=uuid4(),
                workspace_id=workspace_id,
                wallet_id=wallet_id,
                category_id=category_id,
                legs=(
                    TransactionLeg(currency_id=self.rub.id, amount=Decimal(rub_amount)),
                    TransactionLeg(currency_id=wallet_currency_id, amount=Decimal(wallet_amount)),
                ),
                occurred_at=at,
                tags=tags,
                created_at=at,
            )
        )


async def test_rates_endpoint_filters_by_tags_untagged_empty_and_isolates_shared_wallet() -> None:
    env = Environment()
    await env.setup()
    await env.add_expense(env.ws_a, env.exp_a, env.cny_wallet, datetime(2026, 1, 1))
    await env.add_expense(env.ws_a, env.exp_a, env.cny_wallet, datetime(2026, 1, 20))
    await env.add_topup(
        env.ws_a, env.inc_a, env.cny_wallet, env.cny.id, "100", "10", datetime(2026, 1, 5), tags=("обмен",)
    )
    await env.add_topup(
        env.ws_a, env.inc_a, env.cny_wallet, env.cny.id, "200", "10", datetime(2026, 1, 6), tags=("возврат",)
    )
    await env.add_topup(env.ws_a, env.inc_a, env.cny_wallet, env.cny.id, "150", "10", datetime(2026, 1, 7), tags=())
    # Пополнение того же общего кошелька в воркспейсе B с тегом "секрет"
    await env.add_topup(
        env.ws_b, env.inc_b, env.cny_wallet, env.cny.id, "300", "10", datetime(2026, 1, 8), tags=("секрет",)
    )

    url = f"/api/workspaces/{env.ws_a}/analytics/rates"

    # Без фильтра: общая история включает пополнение из B
    all_resp = env.client.get(url, params={"currency_id": str(env.cny.id)})
    assert all_resp.status_code == 200
    assert len(all_resp.json()["points"]) == 4

    # Фильтр по тегу из A
    by_tag = env.client.get(url, params={"currency_id": str(env.cny.id), "tags": "Обмен"})
    assert by_tag.status_code == 200
    assert by_tag.json()["points"] == [{"date": "2026-01-05", "rate": "10.0000000000"}]

    # Фильтр по тегу из другого воркспейса B — не раскрывается
    secret = env.client.get(url, params={"currency_id": str(env.cny.id), "tags": "секрет"})
    assert secret.status_code == 200
    assert secret.json()["points"] == []
    assert secret.json()["wallet_points"] == {}

    # Только без тегов (только локальные A)
    untagged = env.client.get(url, params={"currency_id": str(env.cny.id), "untagged": "true"})
    assert untagged.status_code == 200
    assert untagged.json()["points"] == [{"date": "2026-01-07", "rate": "15.0000000000"}]

    # Комбинация тег + без тегов
    both = env.client.get(url, params={"currency_id": str(env.cny.id), "tags": "обмен", "untagged": "true"})
    assert both.status_code == 200
    assert [p["date"] for p in both.json()["points"]] == ["2026-01-05", "2026-01-07"]

    # Пустой выбор
    empty = env.client.get(url, params={"currency_id": str(env.cny.id), "tags": ""})
    assert empty.status_code == 200
    assert empty.json()["points"] == []
    assert empty.json()["wallet_points"] == {}

    # Невалидный тег -> 400, чужой воркспейс -> 404
    assert env.client.get(url, params={"currency_id": str(env.cny.id), "tags": "#bad"}).status_code == 400
    other_resp = env.client.get(f"/api/workspaces/{uuid4()}/analytics/rates", params={"currency_id": str(env.cny.id)})
    assert other_resp.status_code == 404


async def test_rates_endpoint_cross_rate_with_fixed_rates_and_tags_baseline() -> None:
    env = Environment()
    await env.setup()
    usdt_wallet = (
        await env.wallets.add(
            Wallet(
                id=uuid4(),
                workspace_id=env.ws_a,
                name="UPay",
                icon="wallet",
                currency_id=env.usdt.id,
                created_at=datetime(2026, 1, 1),
            )
        )
    ).id
    await env.add_expense(env.ws_a, env.exp_a, env.cny_wallet, datetime(2026, 1, 1))
    await env.add_expense(env.ws_a, env.exp_a, env.cny_wallet, datetime(2026, 1, 20))
    # Пополнение с тегом "карта" до date_from: 100 RUB / 1 USDT (курс 100)
    await env.add_topup(
        env.ws_a, env.inc_a, usdt_wallet, env.usdt.id, "100", "1", datetime(2026, 1, 2, 10), tags=("карта",)
    )
    # Пополнение с тегом "прочее" позже до date_from: 200 RUB / 1 USDT (курс 200) — не должно перебить baseline!
    await env.add_topup(
        env.ws_a, env.inc_a, usdt_wallet, env.usdt.id, "200", "1", datetime(2026, 1, 4, 10), tags=("прочее",)
    )
    # Ручная фиксация курса USDT -> CNY = 5 внутри периода -> приведённый курс = 100 / 5 = 20
    await env.fixed_rates.add(
        FixedRate(
            id=uuid4(),
            wallet_id=usdt_wallet,
            target_currency_id=env.cny.id,
            rate=Decimal("5"),
            occurred_at=datetime(2026, 1, 10, 12),
        )
    )

    resp = env.client.get(
        f"/api/workspaces/{env.ws_a}/analytics/rates",
        params={
            "currency_id": str(env.cny.id),
            "wallet_id": str(usdt_wallet),
            "tags": "карта",
            "date_from": "2026-01-05T00:00:00",
        },
    )
    assert resp.status_code == 200
    assert resp.json()["points"] == [{"date": "2026-01-10", "rate": "20.0000000000"}]
