import pytest

from tests.api.test_position_analytics import Environment

pytestmark = pytest.mark.smoke


async def test_position_analytics_sum_smoke() -> None:
    env = Environment()
    await env.setup()
    response = env.get()
    assert response.status_code == 200
    assert response.json()["buckets"][0]["expense"] == "80.00"
