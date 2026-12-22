from decimal import Decimal
from uuid import uuid4

import pytest

from core.exceptions import NotFoundError
from core.schemas import (
    ExchangeCurrency,
    ExchangeRate,
    WalletExchangeRate,
    WalletExchangeSource,
    WorkspaceExchangeSources,
)
from core.services import ExchangeRateService
from tests.fakes import InMemoryExchangeRateReader


async def test_groups_and_sorts_wallets_by_currency_and_keeps_wallet_without_rate() -> None:
    workspace_id, user_id = uuid4(), uuid4()
    rub, cny, usdt = (ExchangeCurrency(id=uuid4(), code=code) for code in ("RUB", "CNY", "USDT"))
    rate = ExchangeRate(workspace_amount=Decimal("140"), wallet_amount=Decimal("10"))
    cny_card = WalletExchangeRate(id=uuid4(), name="Карта", rate=rate)
    cny_cash = WalletExchangeRate(id=uuid4(), name="Наличные", rate=None)
    usdt_card = WalletExchangeRate(id=uuid4(), name="Карта", rate=rate)
    sources = WorkspaceExchangeSources(
        workspace_currency=rub,
        sources=[
            WalletExchangeSource(currency=usdt, wallet=usdt_card),
            WalletExchangeSource(currency=cny, wallet=cny_cash),
            WalletExchangeSource(currency=cny, wallet=cny_card),
        ],
    )
    service = ExchangeRateService(InMemoryExchangeRateReader({(workspace_id, user_id): sources}))

    result = await service.get_rates(workspace_id, user_id)

    assert result.workspace_currency == rub
    assert [group.currency for group in result.currencies] == [cny, usdt]
    assert [group.wallets for group in result.currencies] == [[cny_card, cny_cash], [usdt_card]]


async def test_preserves_workspace_with_no_foreign_currency_wallets() -> None:
    workspace_id, user_id = uuid4(), uuid4()
    rub = ExchangeCurrency(id=uuid4(), code="RUB")
    sources = WorkspaceExchangeSources(workspace_currency=rub, sources=[])
    service = ExchangeRateService(InMemoryExchangeRateReader({(workspace_id, user_id): sources}))

    result = await service.get_rates(workspace_id, user_id)

    assert result.workspace_currency == rub
    assert result.currencies == []


async def test_workspace_not_found_for_other_user() -> None:
    workspace_id, user_id = uuid4(), uuid4()
    sources = WorkspaceExchangeSources(workspace_currency=ExchangeCurrency(id=uuid4(), code="RUB"), sources=[])
    service = ExchangeRateService(InMemoryExchangeRateReader({(workspace_id, user_id): sources}))

    with pytest.raises(NotFoundError):
        await service.get_rates(workspace_id, uuid4())
