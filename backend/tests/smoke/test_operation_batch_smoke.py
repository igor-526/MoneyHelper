from uuid import uuid4

import pytest

from core.entities import CategoryType
from tests.api.test_transactions import make_category, make_client, make_environment, transaction_payload

pytestmark = pytest.mark.smoke


@pytest.mark.parametrize("kind", [CategoryType.EXPENSE, CategoryType.INCOME])
async def test_bulk_operations_change_only_selected_records(kind: CategoryType) -> None:
    workspace_id = uuid4()
    wallets, categories, currencies, wallet, _, currency = await make_environment(workspace_id)
    source = await make_category(categories, workspace_id, kind)
    target = await make_category(categories, workspace_id, kind)
    wrong_kind = CategoryType.INCOME if kind is CategoryType.EXPENSE else CategoryType.EXPENSE
    wrong_target = await make_category(categories, workspace_id, wrong_kind)
    client, _ = make_client(
        wallets=wallets,
        categories=categories,
        currencies=currencies,
        workspace_id=workspace_id,
        workspace_currency_id=currency.id,
    )
    resource = "transactions" if kind is CategoryType.EXPENSE else "topups"
    path = f"/api/workspaces/{workspace_id}/{resource}"
    payload = transaction_payload(wallet_id=wallet.id, category_id=source.id, comment="Описание")
    if kind is CategoryType.INCOME:
        payload["legs"] = [{"currency_id": str(currency.id), "amount": payload.pop("amount")}]
    created = [client.post(path, json=payload) for _ in range(3)]
    assert [response.status_code for response in created] == [201, 201, 201]
    selected, other = [response.json()["id"] for response in created[:2]], created[2].json()["id"]

    wrong_payload = {"ids": selected, "category_id": str(wrong_target.id)}
    assert client.post(f"{path}/bulk/move", json=wrong_payload).status_code == 400
    assert client.post(f"{path}/bulk/delete", json={"ids": [*selected, str(uuid4())]}).status_code == 404
    assert client.get(path).json()["total"] == 3
    assert client.post(f"{path}/bulk/move", json={"ids": selected, "category_id": str(target.id)}).status_code == 204
    for response in created[:2]:
        previous = response.json()
        current = client.get(f"{path}/{previous['id']}").json()
        assert current["category_id"] == str(target.id)
        for field in ("legs", "occurred_at", "wallet_id", "comment"):
            assert current[field] == previous[field]
    assert client.post(f"{path}/bulk/delete", json={"ids": []}).status_code == 400
    assert client.post(f"{path}/bulk/delete", json={"ids": selected}).status_code == 204
    assert [item["id"] for item in client.get(path).json()["items"]] == [other]
