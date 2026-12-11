from datetime import UTC, datetime
from uuid import uuid4

import pytest

from core.entities import CategoryType, Wallet
from tests.api.test_transactions import (
    make_category,
    make_client,
    make_currency,
    make_environment,
    transaction_payload,
)

pytestmark = pytest.mark.smoke


async def test_operation_tags_end_to_end_smoke() -> None:
    workspace_id = uuid4()
    wallets, categories, currencies, rub_wallet, expense_cat, rub = await make_environment(workspace_id)
    income_cat = await make_category(categories, workspace_id, CategoryType.INCOME)
    cny = await make_currency(currencies, "CNY")
    cny_wallet = await wallets.add(
        Wallet(
            id=uuid4(),
            workspace_id=workspace_id,
            name="CNY",
            icon="wallet",
            currency_id=cny.id,
            auto_topup_category_id=income_cat.id,
            created_at=datetime(2026, 1, 1, tzinfo=UTC),
        )
    )
    client, _ = make_client(
        wallets=wallets,
        categories=categories,
        currencies=currencies,
        workspace_id=workspace_id,
        workspace_currency_id=rub.id,
    )

    tx_url = f"/api/workspaces/{workspace_id}/transactions"
    topup_url = f"/api/workspaces/{workspace_id}/topups"
    tags_url = f"/api/workspaces/{workspace_id}/tags"
    analytics_url = f"/api/workspaces/{workspace_id}/analytics"

    # 1. Создаём расход с тегами и автопополнением, расход без тегов и ручное пополнение с тегом
    r1 = client.post(
        tx_url,
        json={
            **transaction_payload(wallet_id=cny_wallet.id, category_id=expense_cat.id, amount="10"),
            "auto_topup_amount": "120",
            "tags": ["  Пекин ", "Такси", "пекин"],
        },
    )
    assert r1.status_code == 201
    assert r1.json()["tags"] == ["пекин", "такси"]

    r2 = client.post(
        tx_url,
        json=transaction_payload(wallet_id=rub_wallet.id, category_id=expense_cat.id, amount="50"),
    )
    assert r2.status_code == 201
    assert r2.json()["tags"] == []

    t1 = client.post(
        topup_url,
        json={
            "wallet_id": str(cny_wallet.id),
            "category_id": str(income_cat.id),
            "legs": [
                {"currency_id": str(cny.id), "amount": "100"},
                {"currency_id": str(rub.id), "amount": "1200"},
            ],
            "tags": ["Обмен"],
        },
    )
    assert t1.status_code == 201
    assert t1.json()["tags"] == ["обмен"]

    # 2. Словарь тегов (общий и по типу)
    assert client.get(tags_url).json() == {"items": ["обмен", "пекин", "такси"]}
    assert client.get(tags_url, params={"type": "expense"}).json() == {"items": ["пекин", "такси"]}
    assert client.get(tags_url, params={"type": "income"}).json() == {"items": ["обмен", "пекин", "такси"]}

    # 3. Фильтрация списков, аналитики и курса
    assert client.get(tx_url, params={"tags": "такси"}).json()["total"] == 1
    assert client.get(tx_url, params={"untagged": "true"}).json()["total"] == 1
    assert client.get(tx_url, params={"tags": ""}).json()["total"] == 0
    assert client.get(topup_url, params={"tags": "обмен"}).json()["total"] == 1

    an_resp = client.get(analytics_url, params={"group_by": "category", "type": "expense", "tags": "пекин"})
    assert an_resp.status_code == 200
    assert an_resp.json()["buckets"] == [{"group_key": str(expense_cat.id), "income": "0.00", "expense": "120.00"}]

    rates_resp = client.get(
        f"{analytics_url}/rates",
        params={"currency_id": str(cny.id), "tags": "обмен"},
    )
    assert rates_resp.status_code == 200
    assert len(rates_resp.json()["points"]) == 1

    # 4. Массовое добавление тегов и синхронизация автопополнения
    bulk_resp = client.post(
        f"{tx_url}/bulk/tags",
        json={"ids": [r1.json()["id"], r2.json()["id"]], "tags": ["Отпуск"]},
    )
    assert bulk_resp.status_code == 204
    assert client.get(f"{tx_url}/{r1.json()['id']}").json()["tags"] == ["пекин", "такси", "отпуск"]
    assert client.get(f"{tx_url}/{r2.json()['id']}").json()["tags"] == ["отпуск"]
    assert client.get(tags_url, params={"type": "income"}).json() == {"items": ["обмен", "отпуск", "пекин", "такси"]}

    # 5. Очистка тегов при PUT и исчезновение последнего использования
    put_resp = client.put(
        f"{tx_url}/{r1.json()['id']}",
        json={
            **transaction_payload(wallet_id=cny_wallet.id, category_id=expense_cat.id, amount="10"),
            "auto_topup_amount": "120",
        },
    )
    assert put_resp.status_code == 200
    assert put_resp.json()["tags"] == []
    assert client.get(tags_url).json() == {"items": ["обмен", "отпуск"]}
