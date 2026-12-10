from uuid import uuid4

import pytest

from tests.api.test_analytics import Environment

pytestmark = pytest.mark.smoke


async def test_chart_mixes_direct_and_cross_rates_and_supports_wallet_filter() -> None:
    env = Environment()
    await env.setup()
    root = f"/api/workspaces/{env.workspace_id}"
    rates_url = f"{root}/analytics/rates"
    fixed_url = f"{root}/fixed-rates"
    query = {"currency_id": str(env.usd.id)}
    assert env.client.get(rates_url, params=query).status_code == 400

    await env.add_operation(env.cny_wallet, env.expense, {env.cny.id: "1"})
    await env.topup_cny()
    created = env.client.post(
        fixed_url,
        json={
            "wallet_id": str(env.cny_wallet),
            "target_currency_id": str(env.usd.id),
            "rate": "4",
            "occurred_at": "2026-01-15T17:00:00",
        },
    )
    assert created.status_code == 201
    cross = [{"date": "2026-01-15", "rate": "2.5000000000"}]
    response = env.client.get(rates_url, params=query)
    assert response.status_code == 200
    assert response.json()["quote_currency_id"] == str(env.rub.id)
    assert response.json()["points"] == cross
    assert response.json()["wallet_points"] == {str(env.cny_wallet): cross}

    assert env.client.get(rates_url, params={**query, "quote_currency_id": str(env.cny.id)}).status_code == 400
    assert env.client.get(rates_url, params={**query, "wallet_id": str(uuid4())}).status_code == 404
    earlier = env.client.get(rates_url, params={**query, "date_to": "2026-01-15T16:59:59"})
    assert earlier.status_code == 200
    assert earlier.json()["points"] == []
    assert earlier.json()["wallet_points"] == {}

    direct_wallet = await env.make_wallet(env.usd)
    await env.add_operation(direct_wallet, env.income, {env.rub.id: "100", env.usd.id: "10"})
    response = env.client.get(rates_url, params=query)
    assert response.json()["points"] == [{"date": "2026-01-15", "rate": "6.2500000000"}]
    assert response.json()["wallet_points"] == {
        str(env.cny_wallet): cross,
        str(direct_wallet): [{"date": "2026-01-15", "rate": "10.0000000000"}],
    }
    filtered = env.client.get(rates_url, params={**query, "wallet_id": str(env.cny_wallet)})
    assert filtered.status_code == 200
    assert filtered.json()["points"] == cross
    assert filtered.json()["wallet_points"] == {str(env.cny_wallet): cross}
    assert env.client.delete(f"{fixed_url}/{created.json()['id']}").status_code == 204
    assert env.client.get(rates_url, params=query).json()["wallet_points"] == {
        str(direct_wallet): [{"date": "2026-01-15", "rate": "10.0000000000"}],
    }


async def test_cross_rate_serializes_results_wider_than_rate_input() -> None:
    env = Environment()
    await env.setup()
    root = f"/api/workspaces/{env.workspace_id}"
    await env.add_operation(env.cny_wallet, env.expense, {env.cny.id: "1"})
    await env.add_operation(env.cny_wallet, env.income, {env.rub.id: "1000000000000000", env.cny.id: "0.00000001"})
    created = env.client.post(
        f"{root}/fixed-rates",
        json={
            "wallet_id": str(env.cny_wallet),
            "target_currency_id": str(env.usd.id),
            "rate": "0.0000000001",
            "occurred_at": "2026-01-15T17:00:00",
        },
    )
    assert created.status_code == 201
    response = env.client.get(f"{root}/analytics/rates", params={"currency_id": str(env.usd.id)})
    assert response.status_code == 200
    points = [{"date": "2026-01-15", "rate": "1" + "0" * 33 + ".0000000000"}]
    assert response.json()["points"] == points
    assert response.json()["wallet_points"] == {str(env.cny_wallet): points}
