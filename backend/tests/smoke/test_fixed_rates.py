from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from core.entities import Currency, Wallet, Workspace
from depends.auth import get_current_user
from depends.currency import get_currency_repository
from depends.fixed_rate import get_fixed_rate_repository
from depends.wallet import get_wallet_repository
from depends.workspace import get_workspace_repository
from main import create_app
from tests.fakes import InMemoryCurrencyRepository, InMemoryWalletRepository, InMemoryWorkspaceRepository
from tests.fakes.fixed_rate_repository import InMemoryFixedRateRepository

pytestmark = pytest.mark.smoke


async def test_fixed_rates_api_crud_filters_and_workspace_isolation() -> None:
    created_at = datetime(2026, 11, 30, tzinfo=UTC)
    owner, other_owner = uuid4(), uuid4()
    workspace_id, other_workspace_id = uuid4(), uuid4()
    currency_ids = {code: uuid4() for code in ("RUB", "USDT", "CNY")}
    workspaces = InMemoryWorkspaceRepository()
    wallets = InMemoryWalletRepository()
    rates = InMemoryFixedRateRepository(wallets)
    currencies = InMemoryCurrencyRepository()
    await currencies.upsert_many(
        [
            Currency(id=currency_id, code=code, name=code, decimal_places=2)
            for code, currency_id in currency_ids.items()
        ]
    )

    async def prepare_wallet(workspace_id: UUID, owner_id: UUID) -> Wallet:
        await workspaces.add(
            Workspace(
                id=workspace_id,
                user_id=owner_id,
                currency_id=currency_ids["RUB"],
                name="Воркспейс",
                created_at=created_at,
            )
        )
        return await wallets.add(
            Wallet(
                id=uuid4(),
                workspace_id=workspace_id,
                name="Кошелёк",
                icon="wallet",
                currency_id=currency_ids["USDT"],
                created_at=created_at,
            )
        )

    wallet = await prepare_wallet(workspace_id, owner)
    other_wallet = await prepare_wallet(other_workspace_id, other_owner)
    app = create_app()
    app.dependency_overrides[get_workspace_repository] = lambda: workspaces
    app.dependency_overrides[get_wallet_repository] = lambda: wallets
    app.dependency_overrides[get_fixed_rate_repository] = lambda: rates
    app.dependency_overrides[get_currency_repository] = lambda: currencies
    url = f"/api/workspaces/{workspace_id}/fixed-rates"
    other_url = f"/api/workspaces/{other_workspace_id}/fixed-rates"
    payload = {
        "wallet_id": str(wallet.id),
        "target_currency_id": str(currency_ids["CNY"]),
        "rate": "0.0000000001",
        "occurred_at": "2026-11-30T13:45:00",
    }

    with TestClient(app) as client:
        assert client.get(url).status_code == 401
        app.dependency_overrides[get_current_user] = lambda: owner
        assert client.get(other_url).status_code == 404
        assert client.post(url, json={**payload, "wallet_id": str(other_wallet.id)}).status_code == 404
        for invalid in (
            {"rate": "0"},
            {"rate": "0.00000000001"},
            {"occurred_at": "2026-11-30"},
            {"occurred_at": "2026-11-30T13:45:00Z"},
            {"target_currency_id": str(currency_ids["RUB"])},
            {"target_currency_id": str(currency_ids["USDT"])},
            {"target_currency_id": str(uuid4())},
        ):
            assert client.post(url, json={**payload, **invalid}).status_code == 400

        response = client.post(url, json=payload)
        assert response.status_code == 201
        record = response.json()
        record_url = f"{url}/{record['id']}"
        assert record == {"id": record["id"], **payload}
        assert client.post(url, json={**payload, "occurred_at": "2026-11-29T12:00:00"}).status_code == 201

        response = client.get(
            url,
            params={
                "source_currency_id": str(currency_ids["USDT"]),
                "target_currency_id": str(currency_ids["CNY"]),
                "date_from": "2026-11-30T00:00:00",
                "date_to": payload["occurred_at"],
            },
        )
        assert response.status_code == 200
        assert response.json() == {"items": [record], "total": 1, "limit": 20, "offset": 0}

        app.dependency_overrides[get_current_user] = lambda: other_owner
        other_record_url = f"{other_url}/{record['id']}"
        assert client.put(other_record_url, json={**payload, "wallet_id": str(other_wallet.id)}).status_code == 404
        assert client.delete(other_record_url).status_code == 404
        app.dependency_overrides[get_current_user] = lambda: owner

        replacement = {**payload, "rate": "7.4"}
        response = client.put(record_url, json=replacement)
        assert response.status_code == 200
        assert response.json() == {"id": record["id"], **replacement}
        assert client.delete(record_url).status_code == 204
        assert client.delete(record_url).status_code == 404
        assert client.get(url).json()["total"] == 1
