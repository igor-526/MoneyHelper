from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from core.entities import Category, CategoryType, Currency, Workspace
from depends.auth import get_current_user
from depends.repositories import (
    get_category_repository,
    get_currency_repository,
    get_expense_position_repository,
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
    InMemoryExpensePositionRepository,
    InMemoryFixedRateRepository,
    InMemoryIconRepository,
    InMemoryTransactionRepository,
    InMemoryWalletRepository,
    InMemoryWorkspaceRepository,
)

pytestmark = pytest.mark.smoke


async def test_multi_workspace_wallet_routes_smoke() -> None:
    user_id = uuid4()
    other_user_id = uuid4()
    now = datetime(2026, 12, 1, tzinfo=UTC)
    rub = Currency(id=uuid4(), code="RUB", name="Рубль", decimal_places=2)
    cny = Currency(id=uuid4(), code="CNY", name="Юань", decimal_places=2)
    usd = Currency(id=uuid4(), code="USD", name="Доллар", decimal_places=2)

    currencies = InMemoryCurrencyRepository()
    await currencies.upsert_many([rub, cny, usd])
    categories = InMemoryCategoryRepository()
    workspaces = InMemoryWorkspaceRepository()
    wallets = InMemoryWalletRepository(workspaces=workspaces)
    transactions = InMemoryTransactionRepository(categories, wallets=wallets)
    fixed_rates = InMemoryFixedRateRepository(wallets)
    wallets.bind(transactions=transactions, fixed_rates=fixed_rates)
    workspaces.bind_wallets(wallets)

    ws1 = Workspace(id=uuid4(), user_id=user_id, name="W1", currency_id=rub.id, created_at=now)
    ws2 = Workspace(id=uuid4(), user_id=user_id, name="W2", currency_id=rub.id, created_at=now)
    ws_usd = Workspace(id=uuid4(), user_id=user_id, name="WUSD", currency_id=usd.id, created_at=now)
    ws_other = Workspace(id=uuid4(), user_id=other_user_id, name="Other", currency_id=rub.id, created_at=now)
    for ws in (ws1, ws2, ws_usd, ws_other):
        workspaces.seed(ws)

    inc2 = await categories.add(
        Category(
            id=uuid4(), workspace_id=ws2.id, type=CategoryType.INCOME, name="Пополнение", icon="wallet", created_at=now
        )
    )
    exp2 = await categories.add(
        Category(
            id=uuid4(), workspace_id=ws2.id, type=CategoryType.EXPENSE, name="Расход", icon="wallet", created_at=now
        )
    )

    app = create_app()
    app.dependency_overrides[get_currency_repository] = lambda: currencies
    icons = InMemoryIconRepository()
    app.dependency_overrides[get_icon_repository] = lambda: icons
    app.dependency_overrides[get_category_repository] = lambda: categories
    app.dependency_overrides[get_workspace_repository] = lambda: workspaces
    app.dependency_overrides[get_wallet_repository] = lambda: wallets
    app.dependency_overrides[get_transaction_repository] = lambda: transactions
    app.dependency_overrides[get_expense_position_repository] = lambda: InMemoryExpensePositionRepository(transactions)
    app.dependency_overrides[get_fixed_rate_repository] = lambda: fixed_rates

    # Без авторизации -> 401
    unauth_client = TestClient(app)
    assert unauth_client.get(f"/api/workspaces/{ws1.id}/wallets/available").status_code == 401
    unauth_attach = unauth_client.post(
        f"/api/workspaces/{ws1.id}/wallets/attach",
        json={"wallet_id": str(uuid4())},
    )
    assert unauth_attach.status_code == 401

    app.dependency_overrides[get_current_user] = lambda: user_id
    client = TestClient(app)

    created = client.post(
        f"/api/workspaces/{ws1.id}/wallets",
        json={"name": "Alipay", "icon": "wallet", "currency_id": str(cny.id)},
    )
    assert created.status_code == 201
    wallet_id = created.json()["id"]
    assert created.json()["workspace_count"] == 1

    # /available распознаётся до /{wallet_id} и возвращает Page[WalletOut]
    avail = client.get(f"/api/workspaces/{ws2.id}/wallets/available")
    assert avail.status_code == 200
    assert avail.json()["total"] == 1
    assert avail.json()["items"][0]["id"] == wallet_id
    assert avail.json()["items"][0]["workspace_count"] == 1
    assert avail.json()["items"][0]["auto_topup_category_id"] is None

    # Некорректная пагинация -> 400, чужой воркспейс -> 404
    assert client.get(f"/api/workspaces/{ws2.id}/wallets/available", params={"limit": 0}).status_code == 400
    assert client.get(f"/api/workspaces/{ws_other.id}/wallets/available").status_code == 404

    # Неподходящая категория -> 400; несовместимая основная валюта -> 409; чужой кошелёк -> 404
    bad_cat_resp = client.post(
        f"/api/workspaces/{ws2.id}/wallets/attach",
        json={"wallet_id": wallet_id, "auto_topup_category_id": str(exp2.id)},
    )
    assert bad_cat_resp.status_code == 400
    assert client.post(f"/api/workspaces/{ws_usd.id}/wallets/attach", json={"wallet_id": wallet_id}).status_code == 409
    assert client.post(f"/api/workspaces/{ws2.id}/wallets/attach", json={"wallet_id": str(uuid4())}).status_code == 404

    # Успешное подключение -> 201
    attached = client.post(
        f"/api/workspaces/{ws2.id}/wallets/attach",
        json={"wallet_id": wallet_id, "auto_topup_category_id": str(inc2.id)},
    )
    assert attached.status_code == 201
    assert attached.json()["workspace_count"] == 2
    assert attached.json()["auto_topup_category_id"] == str(inc2.id)

    # Повторное подключение -> 409
    assert client.post(f"/api/workspaces/{ws2.id}/wallets/attach", json={"wallet_id": wallet_id}).status_code == 409

    # Общий реквизит обновляется в обоих воркспейсах
    renamed = client.put(
        f"/api/workspaces/{ws2.id}/wallets/{wallet_id}",
        json={"name": "Alipay Общий", "icon": "credit-card", "currency_id": str(cny.id)},
    )
    assert renamed.status_code == 200
    assert renamed.json()["workspace_count"] == 2
    assert client.get(f"/api/workspaces/{ws1.id}/wallets/{wallet_id}").json()["name"] == "Alipay Общий"

    # Отключение непоследней связи -> 204
    assert client.delete(f"/api/workspaces/{ws1.id}/wallets/{wallet_id}").status_code == 204
    assert client.get(f"/api/workspaces/{ws2.id}/wallets/{wallet_id}").json()["workspace_count"] == 1

    # Удаление последней связи без подтверждения -> 409 с точным текстом
    unconfirmed = client.delete(f"/api/workspaces/{ws2.id}/wallets/{wallet_id}")
    assert unconfirmed.status_code == 409
    assert unconfirmed.json() == {"detail": "Последнее подключение: подтвердите удаление кошелька и всех его данных"}

    # С подтверждением -> 204
    confirmed = client.delete(f"/api/workspaces/{ws2.id}/wallets/{wallet_id}", params={"confirm_delete": "true"})
    assert confirmed.status_code == 204
    assert client.get(f"/api/workspaces/{ws2.id}/wallets/{wallet_id}").status_code == 404
