import pytest

from tests.api.test_products import groups_url, make_client, products_url, seed_product

pytestmark = pytest.mark.smoke


async def test_products_and_groups_end_to_end_smoke() -> None:
    client, workspace_id, catalog = make_client()
    product = seed_product(catalog, workspace_id, "Молоко")

    assert client.get(products_url(workspace_id)).json()["total"] == 1
    created = client.post(groups_url(workspace_id), json={"name": "Молочное"})
    assert created.status_code == 201
    group_id = created.json()["id"]

    linked = client.post(
        groups_url(workspace_id, "/links"),
        json={"parent_ids": [group_id], "product_ids": [str(product.id)], "group_ids": []},
    )
    assert linked.status_code == 204
    detail = client.get(groups_url(workspace_id, f"/{group_id}"))
    assert detail.status_code == 200
    assert detail.json()["products"][0]["id"] == str(product.id)
    assert client.get(groups_url(workspace_id, f"/{group_id}/forbidden-parents")).json()["ids"] == [group_id]

    renamed = client.patch(groups_url(workspace_id, f"/{group_id}"), json={"name": "Молочная продукция"})
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Молочная продукция"

    removed = client.post(
        groups_url(workspace_id, "/links/delete"),
        json={"parent_id": group_id, "product_ids": [str(product.id)], "group_ids": []},
    )
    assert removed.status_code == 204
    assert client.delete(groups_url(workspace_id, f"/{group_id}")).status_code == 204
    assert client.get(products_url(workspace_id, f"/{product.id}")).json()["name"] == "Молоко"
