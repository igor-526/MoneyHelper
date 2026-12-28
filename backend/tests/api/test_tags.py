from datetime import UTC, datetime
from uuid import uuid4

from fastapi.testclient import TestClient

from core.entities import Category, CategoryType, Currency, Wallet, Workspace
from depends.auth import get_current_user
from depends.repositories import (
    get_category_repository,
    get_currency_repository,
    get_expense_position_repository,
    get_file_repository,
    get_transaction_file_repository,
    get_transaction_repository,
    get_wallet_repository,
    get_workspace_repository,
)
from depends.utils import get_s3_url_builder
from main import create_app
from tests.fakes import (
    FakeS3UrlBuilder,
    InMemoryCategoryRepository,
    InMemoryCurrencyRepository,
    InMemoryExpensePositionRepository,
    InMemoryFileRepository,
    InMemoryTransactionFileRepository,
    InMemoryTransactionRepository,
    InMemoryWalletRepository,
    InMemoryWorkspaceRepository,
)

NOW = datetime(2026, 1, 1, tzinfo=UTC)


class Environment:
    def __init__(self) -> None:
        self.categories = InMemoryCategoryRepository()
        self.currencies = InMemoryCurrencyRepository()
        self.wallets = InMemoryWalletRepository()
        self.transactions = InMemoryTransactionRepository(self.categories, self.wallets)
        self.positions = InMemoryExpensePositionRepository(self.transactions)
        self.workspaces = InMemoryWorkspaceRepository()
        self.files = InMemoryFileRepository()
        self.transaction_files = InMemoryTransactionFileRepository(self.files)
        self.url_builder = FakeS3UrlBuilder()
        self.user_id = uuid4()
        self.other_user_id = uuid4()
        self.workspace_id = uuid4()
        self.other_workspace_id = uuid4()

    async def setup(self) -> None:
        self.rub = Currency(id=uuid4(), code="RUB", name="RUB", decimal_places=2)
        self.cny = Currency(id=uuid4(), code="CNY", name="CNY", decimal_places=2)
        await self.currencies.upsert_many([self.rub, self.cny])
        self.workspaces.seed(
            Workspace(
                id=self.workspace_id, user_id=self.user_id, name="Основной", currency_id=self.rub.id, created_at=NOW
            )
        )
        self.workspaces.seed(
            Workspace(
                id=self.other_workspace_id,
                user_id=self.user_id,
                name="Другой",
                currency_id=self.rub.id,
                created_at=NOW,
            )
        )
        self.income = await self.categories.add(
            Category(
                id=uuid4(),
                workspace_id=self.workspace_id,
                type=CategoryType.INCOME,
                name="Пополнение",
                icon="wallet",
                created_at=NOW,
            )
        )
        self.expense = await self.categories.add(
            Category(
                id=uuid4(),
                workspace_id=self.workspace_id,
                type=CategoryType.EXPENSE,
                name="Еда",
                icon="wallet",
                created_at=NOW,
            )
        )
        self.other_expense = await self.categories.add(
            Category(
                id=uuid4(),
                workspace_id=self.other_workspace_id,
                type=CategoryType.EXPENSE,
                name="Чужая",
                icon="wallet",
                created_at=NOW,
            )
        )
        self.rub_wallet = await self.wallets.add(
            Wallet(
                id=uuid4(),
                workspace_id=self.workspace_id,
                name="RUB",
                icon="wallet",
                currency_id=self.rub.id,
                created_at=NOW,
            )
        )
        self.cny_wallet = await self.wallets.add(
            Wallet(
                id=uuid4(),
                workspace_id=self.workspace_id,
                name="CNY",
                icon="wallet",
                currency_id=self.cny.id,
                auto_topup_category_id=self.income.id,
                created_at=NOW,
            )
        )
        self.other_wallet = await self.wallets.add(
            Wallet(
                id=uuid4(),
                workspace_id=self.other_workspace_id,
                name="Other",
                icon="wallet",
                currency_id=self.rub.id,
                created_at=NOW,
            )
        )

    def client(self, *, authenticated: bool = True, user_id=None) -> TestClient:
        app = create_app()
        app.dependency_overrides[get_category_repository] = lambda: self.categories
        app.dependency_overrides[get_currency_repository] = lambda: self.currencies
        app.dependency_overrides[get_wallet_repository] = lambda: self.wallets
        app.dependency_overrides[get_transaction_repository] = lambda: self.transactions
        app.dependency_overrides[get_workspace_repository] = lambda: self.workspaces
        app.dependency_overrides[get_expense_position_repository] = lambda: self.positions
        app.dependency_overrides[get_file_repository] = lambda: self.files
        app.dependency_overrides[get_transaction_file_repository] = lambda: self.transaction_files
        app.dependency_overrides[get_s3_url_builder] = lambda: self.url_builder
        if authenticated:
            uid = user_id if user_id is not None else self.user_id
            app.dependency_overrides[get_current_user] = lambda: uid
        return TestClient(app)


async def test_tags_endpoint_combines_and_filters_by_type_and_auto_prunes() -> None:
    env = Environment()
    await env.setup()
    client = env.client()

    # Создаём расход, ручное пополнение, расход с автопополнением и операцию в другом воркспейсе
    exp = client.post(
        f"/api/workspaces/{env.workspace_id}/transactions",
        json={
            "wallet_id": str(env.rub_wallet.id),
            "category_id": str(env.expense.id),
            "amount": "100",
            "tags": ["Кафе", "Поездка", "временный"],
        },
    )
    assert exp.status_code == 201
    exp_id = exp.json()["id"]

    topup = client.post(
        f"/api/workspaces/{env.workspace_id}/topups",
        json={
            "wallet_id": str(env.rub_wallet.id),
            "category_id": str(env.income.id),
            "legs": [{"currency_id": str(env.rub.id), "amount": "500"}],
            "tags": ["Зарплата", "поездка"],
        },
    )
    assert topup.status_code == 201

    auto_exp = client.post(
        f"/api/workspaces/{env.workspace_id}/transactions",
        json={
            "wallet_id": str(env.cny_wallet.id),
            "category_id": str(env.expense.id),
            "amount": "10",
            "auto_topup_amount": "120",
            "tags": ["пекин"],
        },
    )
    assert auto_exp.status_code == 201

    other_exp = client.post(
        f"/api/workspaces/{env.other_workspace_id}/transactions",
        json={
            "wallet_id": str(env.other_wallet.id),
            "category_id": str(env.other_expense.id),
            "amount": "50",
            "tags": ["личный"],
        },
    )
    assert other_exp.status_code == 201

    tags_url = f"/api/workspaces/{env.workspace_id}/tags"
    assert client.get(tags_url).json() == {"items": ["временный", "зарплата", "кафе", "пекин", "поездка"]}
    assert client.get(tags_url, params={"type": "expense"}).json() == {
        "items": ["временный", "кафе", "пекин", "поездка"]
    }
    assert client.get(tags_url, params={"type": "income"}).json() == {"items": ["зарплата", "пекин", "поездка"]}

    # После снятия тега `временный` он исчезает из словаря
    put = client.put(
        f"/api/workspaces/{env.workspace_id}/transactions/{exp_id}",
        json={
            "wallet_id": str(env.rub_wallet.id),
            "category_id": str(env.expense.id),
            "amount": "100",
            "tags": ["кафе", "поездка"],
        },
    )
    assert put.status_code == 200
    assert client.get(tags_url).json() == {"items": ["зарплата", "кафе", "пекин", "поездка"]}
    assert client.get(tags_url, params={"type": "expense"}).json() == {"items": ["кафе", "пекин", "поездка"]}

    # После удаления расхода с автопополнением исчезает `пекин` и из expense, и из income
    assert client.delete(f"/api/workspaces/{env.workspace_id}/transactions/{auto_exp.json()['id']}").status_code == 204
    assert client.get(tags_url).json() == {"items": ["зарплата", "кафе", "поездка"]}
    assert client.get(tags_url, params={"type": "income"}).json() == {"items": ["зарплата", "поездка"]}


async def test_tags_endpoint_validation_and_isolation() -> None:
    env = Environment()
    await env.setup()
    client = env.client()
    tags_url = f"/api/workspaces/{env.workspace_id}/tags"

    assert client.get(tags_url, params={"type": "transfer"}).status_code == 400
    assert client.get(tags_url, params={"extra": "1"}).status_code == 400
    assert env.client(authenticated=False).get(tags_url).status_code == 401
    assert env.client(user_id=env.other_user_id).get(tags_url).status_code == 404
    assert client.get(f"/api/workspaces/{uuid4()}/tags").status_code == 404
