from uuid import uuid4

import pytest

from core.entities import CategoryType
from tests.api.test_transactions import (
    make_category,
    make_client,
    make_currency,
    make_environment,
    transaction_payload,
)

pytestmark = pytest.mark.smoke


async def test_auto_topup_lifecycle_and_analytics() -> None:
    workspace_id = uuid4()
    wallets, categories, currencies, _, expense, rub = await make_environment(workspace_id)
    cny = await make_currency(currencies, code="CNY")
    income = await make_category(categories, workspace_id, CategoryType.INCOME)
    client, workspace_id = make_client(
        wallets=wallets,
        categories=categories,
        currencies=currencies,
        workspace_id=workspace_id,
        workspace_currency_id=rub.id,
    )
    root = f"/api/workspaces/{workspace_id}"
    wallet_payload = {"name": "Карта", "icon": "wallet", "currency_id": str(cny.id)}
    configured = {**wallet_payload, "auto_topup_category_id": str(income.id)}
    assert client.post(f"{root}/wallets", json={**configured, "currency_id": str(rub.id)}).status_code == 400
    missing = {**configured, "auto_topup_category_id": str(uuid4())}
    wrong_type = {**configured, "auto_topup_category_id": str(expense.id)}
    assert client.post(f"{root}/wallets", json=missing).status_code == 404
    assert client.post(f"{root}/wallets", json=wrong_type).status_code == 400
    wallet = client.post(f"{root}/wallets", json=configured)
    assert wallet.status_code == 201
    assert wallet.json()["auto_topup_category_id"] == str(income.id)
    wallet_id = wallet.json()["id"]
    assert client.put(f"{root}/wallets/{wallet_id}", json=configured).status_code == 400
    changed_currency = {**wallet_payload, "currency_id": str(rub.id)}
    assert client.put(f"{root}/wallets/{wallet_id}", json=changed_currency).status_code == 409

    payload = transaction_payload(
        wallet_id=wallet_id, category_id=expense.id, amount="3", occurred_at="2026-01-15T10:00"
    )
    assert client.post(f"{root}/transactions", json={**payload, "auto_topup_amount": "36.001"}).status_code == 400
    created = client.post(f"{root}/transactions", json={**payload, "auto_topup_amount": "36"})
    assert created.status_code == 201
    assert created.json()["auto_topup_amount"] == "36"
    expense_id = created.json()["id"]
    expense_url = f"{root}/transactions/{expense_id}"
    topup = client.get(f"{root}/topups").json()["items"][0]
    category_change = client.put(
        f"{root}/categories/{expense.id}", json={"type": "income", "name": expense.name, "icon": expense.icon}
    )
    assert category_change.status_code == 409
    assert topup["linked_expense_id"] == expense_id
    assert topup["category_id"] == str(income.id)
    assert topup["workspace_amount"] == "36"
    assert {leg["currency_id"]: leg["amount"] for leg in topup["legs"]} == {str(cny.id): "3", str(rub.id): "36"}
    topup_url = f"{root}/topups/{topup['id']}"
    assert client.delete(topup_url).status_code == 409
    direct_edit = client.put(
        topup_url, json={"wallet_id": wallet_id, "category_id": str(income.id), "legs": topup["legs"]}
    )
    assert direct_edit.status_code == 409

    rates_url = f"{root}/analytics/rates"
    rates_params = {"currency_id": str(cny.id)}
    rates = client.get(rates_url, params=rates_params)
    assert rates.json()["points"] == [{"date": "2026-01-15", "rate": "12.0000000000"}]
    assert rates.json()["wallet_points"] == {wallet_id: rates.json()["points"]}
    analytics = client.get(f"{root}/analytics", params={"group_by": "wallet", "include_excluded": "true"})
    assert analytics.json()["buckets"] == [{"group_key": wallet_id, "income": "0.00", "expense": "36.00"}]

    excluded = {**payload, "auto_topup_amount": "42", "exclude_from_analytics": True}
    assert client.put(expense_url, json=excluded).status_code == 200
    assert client.get(topup_url).json()["exclude_from_analytics"] is True
    excluded_rates = client.get(rates_url, params=rates_params).json()
    assert excluded_rates["points"] == []
    assert excluded_rates["wallet_points"] == {}
    included = client.get(rates_url, params={**rates_params, "include_excluded": "true"})
    assert included.json()["points"] == [{"date": "2026-01-15", "rate": "14.0000000000"}]
    assert included.json()["wallet_points"] == {wallet_id: included.json()["points"]}
    assert client.get(expense_url).json()["auto_topup_amount"] == "42"
    assert client.put(expense_url, json=payload).status_code == 200
    assert client.get(topup_url).status_code == 404
    assert client.get(expense_url).json()["auto_topup_amount"] is None
    assert client.put(expense_url, json={**payload, "auto_topup_amount": "36"}).status_code == 200
    replacement = await make_category(categories, workspace_id, CategoryType.EXPENSE)
    move = client.post(
        f"{root}/transactions/bulk/move", json={"ids": [expense_id], "category_id": str(replacement.id)}
    )
    assert move.status_code == 204
    assert client.get(expense_url).json()["category_id"] == str(replacement.id)
    linked = client.get(f"{root}/topups").json()["items"][0]
    assert linked["category_id"] == str(income.id)
    assert client.post(f"{root}/topups/bulk/delete", json={"ids": [linked["id"]]}).status_code == 409
    assert client.post(f"{root}/transactions/bulk/delete", json={"ids": [expense_id]}).status_code == 204
    assert client.get(f"{root}/topups").json()["total"] == 0


async def test_expense_equivalents_use_matching_wallet_and_operation_time() -> None:
    workspace_id = uuid4()
    wallets, categories, currencies, rub_wallet, expense, rub = await make_environment(workspace_id)
    cny = await make_currency(currencies, code="CNY")
    income = await make_category(categories, workspace_id, CategoryType.INCOME)
    client, workspace_id = make_client(
        wallets=wallets,
        categories=categories,
        currencies=currencies,
        workspace_id=workspace_id,
        workspace_currency_id=rub.id,
    )
    root = f"/api/workspaces/{workspace_id}"
    wallet_ids = []
    for name in ["Первый", "Второй"]:
        wallet = client.post(f"{root}/wallets", json={"name": name, "icon": "wallet", "currency_id": str(cny.id)})
        assert wallet.status_code == 201
        wallet_ids.append(wallet.json()["id"])

    for wallet_id, amount, day in [
        (wallet_ids[0], "10", 1),
        (wallet_ids[0], "14", 3),
        (wallet_ids[0], "20", 4),
        (wallet_ids[1], "2", 1),
    ]:
        topup = client.post(
            f"{root}/topups",
            json={
                "wallet_id": wallet_id,
                "category_id": str(income.id),
                "legs": [{"currency_id": str(cny.id), "amount": "1"}, {"currency_id": str(rub.id), "amount": amount}],
                "occurred_at": f"2026-01-0{day}T12:00",
            },
        )
        assert topup.status_code == 201

    for wallet_id, date in [
        (wallet_ids[0], "2025-12-31T12:00"),
        (wallet_ids[0], "2026-01-03T12:00"),
        (str(rub_wallet.id), "2026-01-04T12:00"),
    ]:
        response = client.post(
            f"{root}/transactions",
            json=transaction_payload(wallet_id=wallet_id, category_id=expense.id, amount="3", occurred_at=date),
        )
        assert response.status_code == 201

    assert [item["workspace_amount"] for item in client.get(f"{root}/transactions").json()["items"]] == [
        "3",
        "36.00",
        None,
    ]
    page = client.get(f"{root}/transactions", params={"wallet_id": wallet_ids[0], "limit": 1}).json()
    assert page["total"] == 2
    assert page["items"][0]["workspace_amount"] == "36.00"


async def test_auto_topup_history_with_non_rub_workspace_currency() -> None:
    workspace_id = uuid4()
    wallets, categories, currencies, rub_wallet, expense, rub = await make_environment(workspace_id)
    cny = await make_currency(currencies, code="CNY")
    income = await make_category(categories, workspace_id, CategoryType.INCOME)
    client, workspace_id = make_client(
        wallets=wallets,
        categories=categories,
        currencies=currencies,
        workspace_id=workspace_id,
        workspace_currency_id=cny.id,
    )
    root = f"/api/workspaces/{workspace_id}"
    payload = transaction_payload(
        wallet_id=rub_wallet.id, category_id=expense.id, amount="3", occurred_at="2026-01-15T10:00"
    )
    assert client.post(f"{root}/transactions", json={**payload, "auto_topup_amount": "2"}).status_code == 400
    wallet = client.post(
        f"{root}/wallets",
        json={"name": "Карта", "icon": "wallet", "currency_id": str(rub.id), "auto_topup_category_id": str(income.id)},
    )
    assert wallet.status_code == 201
    expense_response = client.post(
        f"{root}/transactions",
        json={**payload, "wallet_id": wallet.json()["id"], "auto_topup_amount": "2"},
    )
    assert expense_response.status_code == 201

    url = f"{root}/analytics/rates"
    rub_base = {"currency_id": str(rub.id)}
    response = client.get(url, params=rub_base)
    assert response.json()["quote_currency_id"] == str(cny.id)
    assert client.get(url, params={**rub_base, "quote_currency_id": str(cny.id)}).json() == response.json()
    assert response.status_code == 200
    assert response.json()["points"] == [{"date": "2026-01-15", "rate": "0.6666666667"}]
    assert client.get(url, params={**rub_base, "quote_currency_id": str(uuid4())}).status_code == 400
