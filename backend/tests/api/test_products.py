from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from core.entities import Product, ProductGroup, Workspace
from depends.auth import get_current_user
from depends.repositories import get_product_group_repository, get_product_repository, get_workspace_repository
from main import create_app
from tests.fakes import (
    InMemoryProductCatalog,
    InMemoryProductGroupRepository,
    InMemoryProductRepository,
    InMemoryWorkspaceRepository,
)
from tests.fakes.product_repository import Purchase

CREATED = datetime(2026, 1, 1, tzinfo=UTC)


def make_client(
    *,
    catalog: InMemoryProductCatalog | None = None,
    workspaces: InMemoryWorkspaceRepository | None = None,
    user_id: UUID | None = None,
    workspace_id: UUID | None = None,
    authenticated: bool = True,
) -> tuple[TestClient, UUID, InMemoryProductCatalog]:
    catalog = catalog if catalog is not None else InMemoryProductCatalog()
    workspaces = workspaces if workspaces is not None else InMemoryWorkspaceRepository()
    user_id = user_id if user_id is not None else uuid4()
    workspace_id = workspace_id if workspace_id is not None else uuid4()
    workspaces.seed(Workspace(id=workspace_id, user_id=user_id, created_at=CREATED, name="Т", currency_id=uuid4()))
    app = create_app()
    app.dependency_overrides[get_product_repository] = lambda: InMemoryProductRepository(catalog)
    app.dependency_overrides[get_product_group_repository] = lambda: InMemoryProductGroupRepository(catalog)
    app.dependency_overrides[get_workspace_repository] = lambda: workspaces
    if authenticated:
        app.dependency_overrides[get_current_user] = lambda: user_id
    return TestClient(app), workspace_id, catalog


def products_url(workspace_id: UUID, suffix: str = "") -> str:
    return f"/api/workspaces/{workspace_id}/products{suffix}"


def groups_url(workspace_id: UUID, suffix: str = "") -> str:
    return f"/api/workspaces/{workspace_id}/product-groups{suffix}"


def seed_product(catalog: InMemoryProductCatalog, workspace_id: UUID, name: str, *, offset: int = 0) -> Product:
    product = Product(workspace_id=workspace_id, name=name, created_at=CREATED + timedelta(seconds=offset))
    return catalog.add_product(product)


async def test_product_list_filters_pagination_and_zero_stats() -> None:
    client, workspace_id, catalog = make_client()
    milk = seed_product(catalog, workspace_id, "Молоко", offset=1)
    cheese = seed_product(catalog, workspace_id, "Сыр", offset=2)
    catalog.purchases.append(
        Purchase(
            product_id=milk.id,
            occurred_at=datetime(2026, 2, 1),
            transaction_id=uuid4(),
            position_id=uuid4(),
            amount=Decimal("80"),
            quantity=Decimal("1"),
            unit="л",
            currency_code="RUB",
        )
    )
    catalog.purchases.append(
        Purchase(
            product_id=milk.id,
            occurred_at=datetime(2026, 3, 1),
            transaction_id=uuid4(),
            position_id=uuid4(),
            amount=Decimal("90"),
            quantity=Decimal("2"),
            unit="л",
            currency_code="RUB",
            visible=False,
        )
    )
    group = catalog.add_group(ProductGroup(workspace_id=workspace_id, name="Молочное", created_at=CREATED))
    catalog.product_links.add((group.id, milk.id))

    listed = client.get(products_url(workspace_id), params={"limit": 1, "offset": 0})
    assert listed.status_code == 200
    assert listed.json()["total"] == 2
    assert listed.json()["items"][0]["id"] == str(milk.id)
    assert listed.json()["items"][0]["purchase_count"] == 1
    assert listed.json()["items"][0]["last_amount"] == "80"
    assert listed.json()["items"][0]["last_currency_code"] == "RUB"
    assert listed.json()["items"][0]["group_count"] == 1

    searched = client.get(products_url(workspace_id), params={"search": "сы"})
    assert [item["name"] for item in searched.json()["items"]] == ["Сыр"]

    ungrouped = client.get(products_url(workspace_id), params={"ungrouped": "true"})
    assert [item["id"] for item in ungrouped.json()["items"]] == [str(cheese.id)]
    assert ungrouped.json()["items"][0]["purchase_count"] == 0
    assert ungrouped.json()["items"][0]["last_amount"] is None

    direct = client.get(products_url(workspace_id), params={"group_id": str(group.id)})
    assert [item["id"] for item in direct.json()["items"]] == [str(milk.id)]

    detail = client.get(products_url(workspace_id, f"/{milk.id}"))
    assert detail.status_code == 200
    assert detail.json()["groups"] == [{"id": str(group.id), "name": "Молочное"}]


async def test_create_root_group_without_parents() -> None:
    client, workspace_id, catalog = make_client()

    response = client.post(groups_url(workspace_id), json={"name": "Корневая"})

    assert response.status_code == 201
    body = response.json()
    assert body["parent_count"] == 0
    assert body["product_count"] == 0
    assert body["group_count"] == 0
    roots = client.get(groups_url(workspace_id), params={"root": "true"})
    assert [item["id"] for item in roots.json()["items"]] == [body["id"]]
    assert catalog.group_links == set()


async def test_product_groups_create_rename_delete_and_roots() -> None:
    client, workspace_id, catalog = make_client()
    product = seed_product(catalog, workspace_id, "Молоко")
    parent = client.post(groups_url(workspace_id), json={"name": "Молочная продукция"})
    assert parent.status_code == 201
    other = client.post(groups_url(workspace_id), json={"name": "Завтрак"})
    assert other.status_code == 201
    nested = client.post(
        groups_url(workspace_id),
        json={"name": "Молоко", "parent_ids": [parent.json()["id"], other.json()["id"]]},
    )
    assert nested.status_code == 201
    assert nested.json()["parent_count"] == 2

    duplicate = client.post(groups_url(workspace_id), json={"name": "Завтрак"})
    assert duplicate.status_code == 409

    missing = client.get(groups_url(workspace_id, f"/{uuid4()}"))
    assert missing.status_code == 404

    renamed = client.patch(groups_url(workspace_id, f"/{nested.json()['id']}"), json={"name": "Молоко 3,2%"})
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Молоко 3,2%"
    conflict = client.patch(groups_url(workspace_id, f"/{nested.json()['id']}"), json={"name": "Завтрак"})
    assert conflict.status_code == 409

    roots = client.get(groups_url(workspace_id), params={"root": "true"})
    assert {item["name"] for item in roots.json()["items"]} == {"Молочная продукция", "Завтрак"}

    linked = client.post(
        groups_url(workspace_id, "/links"),
        json={"parent_ids": [nested.json()["id"]], "product_ids": [str(product.id)], "group_ids": []},
    )
    assert linked.status_code == 204

    detail = client.get(groups_url(workspace_id, f"/{parent.json()['id']}"))
    assert detail.status_code == 200
    assert [item["id"] for item in detail.json()["groups"]] == [nested.json()["id"]]
    assert detail.json()["products"] == []

    deleted = client.delete(groups_url(workspace_id, f"/{parent.json()['id']}"))
    assert deleted.status_code == 204
    assert product.id in catalog.products
    assert UUID(nested.json()["id"]) in catalog.groups
    child = client.get(groups_url(workspace_id, f"/{nested.json()['id']}"))
    assert child.json()["parent_count"] == 1
    assert child.json()["parents"] == [{"id": other.json()["id"], "name": "Завтрак"}]
    assert client.get(products_url(workspace_id, f"/{product.id}")).json()["purchase_count"] == 0


async def test_product_group_links_cycle_idempotency_and_atomicity() -> None:
    client, workspace_id, catalog = make_client()
    milk = seed_product(catalog, workspace_id, "Молоко")
    cheese = seed_product(catalog, workspace_id, "Сыр")
    dairy = client.post(groups_url(workspace_id), json={"name": "Молочная продукция"}).json()
    breakfast = client.post(groups_url(workspace_id), json={"name": "Завтрак"}).json()
    milk_group = client.post(groups_url(workspace_id), json={"name": "Молоко"}).json()
    cheese_group = client.post(groups_url(workspace_id), json={"name": "Сыр"}).json()

    added = client.post(
        groups_url(workspace_id, "/links"),
        json={
            "parent_ids": [dairy["id"], breakfast["id"], milk_group["id"]],
            "product_ids": [str(milk.id), str(cheese.id)],
            "group_ids": [],
        },
    )
    assert added.status_code == 204
    assert len(catalog.product_links) == 6

    repeated = client.post(
        groups_url(workspace_id, "/links"),
        json={"parent_ids": [dairy["id"]], "product_ids": [str(milk.id)], "group_ids": []},
    )
    assert repeated.status_code == 204
    assert len(catalog.product_links) == 6

    nested = client.post(
        groups_url(workspace_id, "/links"),
        json={"parent_ids": [dairy["id"]], "product_ids": [], "group_ids": [milk_group["id"]]},
    )
    assert nested.status_code == 204
    deeper = client.post(
        groups_url(workspace_id, "/links"),
        json={"parent_ids": [milk_group["id"]], "product_ids": [], "group_ids": [cheese_group["id"]]},
    )
    assert deeper.status_code == 204

    direct = client.post(
        groups_url(workspace_id, "/links"),
        json={"parent_ids": [dairy["id"]], "product_ids": [str(milk.id)], "group_ids": [dairy["id"]]},
    )
    assert direct.status_code == 409
    assert "Молочная продукция" in direct.json()["detail"]

    before = set(catalog.group_links)
    cycle = client.post(
        groups_url(workspace_id, "/links"),
        json={
            "parent_ids": [cheese_group["id"]],
            "product_ids": [str(milk.id)],
            "group_ids": [dairy["id"]],
        },
    )
    assert cycle.status_code == 409
    assert "Молочная продукция" in cycle.json()["detail"]
    assert catalog.group_links == before
    linked_products = {(str(group_id), str(product_id)) for group_id, product_id in catalog.product_links}
    assert (cheese_group["id"], str(milk.id)) not in linked_products

    forbidden = client.get(groups_url(workspace_id, f"/{dairy['id']}/forbidden-parents"))
    assert forbidden.status_code == 200
    assert set(forbidden.json()["ids"]) == {dairy["id"], milk_group["id"], cheese_group["id"]}

    removed = client.post(
        groups_url(workspace_id, "/links/delete"),
        json={"parent_id": dairy["id"], "product_ids": [str(milk.id)], "group_ids": []},
    )
    assert removed.status_code == 204
    assert (UUID(dairy["id"]), milk.id) not in catalog.product_links
    assert (UUID(breakfast["id"]), milk.id) in catalog.product_links


async def test_product_endpoints_require_session_and_hide_foreign_workspace() -> None:
    client, workspace_id, catalog = make_client(authenticated=False)
    assert client.get(products_url(workspace_id)).status_code == 401
    assert client.get(groups_url(workspace_id)).status_code == 401

    user_id = uuid4()
    workspaces = InMemoryWorkspaceRepository()
    catalog = InMemoryProductCatalog()
    client, workspace_id, catalog = make_client(catalog=catalog, workspaces=workspaces, user_id=user_id)
    other_id = uuid4()
    workspaces.seed(Workspace(id=other_id, user_id=user_id, created_at=CREATED, name="Другой", currency_id=uuid4()))
    product = seed_product(catalog, workspace_id, "Молоко")
    group = client.post(groups_url(workspace_id), json={"name": "Молочное"}).json()

    assert client.get(products_url(other_id, f"/{product.id}")).status_code == 404
    assert client.get(groups_url(other_id, f"/{group['id']}")).status_code == 404
    foreign = client.post(
        groups_url(other_id, "/links"),
        json={"parent_ids": [group["id"]], "product_ids": [str(product.id)], "group_ids": []},
    )
    assert foreign.status_code == 404
    assert catalog.product_links == set()
    assert client.get(products_url(uuid4())).status_code == 404
