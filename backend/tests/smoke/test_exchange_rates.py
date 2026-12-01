from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from core.entities.exchange_rate import ExchangeCurrency, ExchangeRate, FixedExchangeRate, WalletExchangeRate
from core.protocols.exchange_rate import WalletExchangeSource, WorkspaceExchangeSources
from core.services.exchange_rate import ExchangeRateService
from depends.auth import get_current_user
from depends.exchange_rate import get_exchange_rate_service
from main import create_app
from tests.fakes.exchange_rate import InMemoryExchangeRateReader

pytestmark = pytest.mark.smoke


def test_exchange_rates_endpoint_serializes_exact_amounts_and_checks_workspace_scope() -> None:
    workspace_id, user_id = uuid4(), uuid4()
    rub = ExchangeCurrency(uuid4(), "RUB")
    cny = ExchangeCurrency(uuid4(), "CNY")
    usdt = ExchangeCurrency(uuid4(), "USDT")
    with_rate = WalletExchangeRate(
        uuid4(),
        "Карта",
        ExchangeRate(Decimal("45.01"), Decimal("3.00")),
        [FixedExchangeRate(usdt, Decimal("0.0000000001"))],
    )
    without_rate = WalletExchangeRate(uuid4(), "Наличные", None)
    sources = WorkspaceExchangeSources(
        rub, [WalletExchangeSource(cny, with_rate), WalletExchangeSource(cny, without_rate)]
    )
    reader = InMemoryExchangeRateReader({(workspace_id, user_id): sources})
    app = create_app()
    app.dependency_overrides[get_exchange_rate_service] = lambda: ExchangeRateService(reader)
    url = f"/api/workspaces/{workspace_id}/exchange-rates"

    with TestClient(app) as client:
        assert client.get(url).status_code == 401
        app.dependency_overrides[get_current_user] = lambda: uuid4()
        assert client.get(url).status_code == 404
        app.dependency_overrides[get_current_user] = lambda: user_id
        assert client.get(f"/api/workspaces/{uuid4()}/exchange-rates").status_code == 404
        response = client.get(url)

    assert response.status_code == 200
    assert response.json() == {
        "workspace_currency": {"id": str(rub.id), "code": "RUB"},
        "currencies": [
            {
                "currency": {"id": str(cny.id), "code": "CNY"},
                "wallets": [
                    {
                        "id": str(with_rate.id),
                        "name": "Карта",
                        "rate": {"workspace_amount": "45.01", "wallet_amount": "3.00"},
                        "fixed_rates": [
                            {"target_currency": {"id": str(usdt.id), "code": "USDT"}, "rate": "0.0000000001"}
                        ],
                    },
                    {"id": str(without_rate.id), "name": "Наличные", "rate": None, "fixed_rates": []},
                ],
            },
        ],
    }
