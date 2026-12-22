from decimal import Decimal
from unittest.mock import create_autospec
from uuid import UUID, uuid4

from core.protocols.repositories import TopupLegsForRatesReaderProtocol
from core.schemas import TopupLegRecord
from core.services import RateAveragingService


async def average_rates(legs: list[TopupLegRecord], target_id: UUID, source_ids: set[UUID]) -> dict[UUID, Decimal]:
    reader = create_autospec(TopupLegsForRatesReaderProtocol, instance=True)
    reader.list_topup_legs_for_rates.return_value = legs
    return await RateAveragingService(reader).average_rates(uuid4(), target_id, source_ids, wallet_id=None)


async def test_averages_single_pair_across_multiple_topups() -> None:
    target_id = uuid4()
    source_id = uuid4()
    transaction_a = uuid4()
    transaction_b = uuid4()
    legs = [
        TopupLegRecord(transaction_id=transaction_a, currency_id=target_id, amount=Decimal("10000")),
        TopupLegRecord(transaction_id=transaction_a, currency_id=source_id, amount=Decimal("780")),
        TopupLegRecord(transaction_id=transaction_b, currency_id=target_id, amount=Decimal("5000")),
        TopupLegRecord(transaction_id=transaction_b, currency_id=source_id, amount=Decimal("400")),
    ]

    rates = await average_rates(legs, target_id, {source_id})

    expected = ((Decimal("10000") / Decimal("780")) + (Decimal("5000") / Decimal("400"))) / 2
    assert rates == {source_id: expected}


async def test_source_currency_without_matching_topup_is_absent() -> None:
    target_id = uuid4()
    rated_source = uuid4()
    unrated_source = uuid4()
    transaction_id = uuid4()
    legs = [
        TopupLegRecord(transaction_id=transaction_id, currency_id=target_id, amount=Decimal("100")),
        TopupLegRecord(transaction_id=transaction_id, currency_id=rated_source, amount=Decimal("10")),
    ]

    rates = await average_rates(legs, target_id, {rated_source, unrated_source})

    assert unrated_source not in rates
    assert rates[rated_source] == Decimal("10")


async def test_empty_topup_legs_yield_no_rates() -> None:
    assert await average_rates([], uuid4(), {uuid4()}) == {}


async def test_topup_without_target_leg_is_ignored() -> None:
    target_id = uuid4()
    source_id = uuid4()
    transaction_id = uuid4()
    legs = [TopupLegRecord(transaction_id=transaction_id, currency_id=source_id, amount=Decimal("10"))]

    assert await average_rates(legs, target_id, {source_id}) == {}
