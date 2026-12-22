from decimal import Decimal
from uuid import uuid4

from core.entities import Currency


def test_allocate_gives_first_share_the_remaining_cent_for_equal_weights() -> None:
    currency = Currency(id=uuid4(), code="USDT", name="USDT", decimal_places=2)
    assert currency.allocate(Decimal(1), [Decimal(1)] * 3) == [
        Decimal("0.34"),
        Decimal("0.33"),
        Decimal("0.33"),
    ]
