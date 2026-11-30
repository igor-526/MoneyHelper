from decimal import Decimal
from uuid import uuid4

import pytest

from core.entities.exchange_rate import ExchangeCurrency, ExchangeRate, WalletExchangeRate
from core.exceptions import NotFoundError
from core.protocols.exchange_rate import WalletExchangeSource, WorkspaceExchangeSources
from core.services.exchange_rate import ExchangeRateService
from tests.fakes.exchange_rate import InMemoryExchangeRateReader


async def test_groups_and_sorts_wallets_by_currency_and_keeps_wallet_without_rate() -> None:
    workspace_id, user_id = uuid4(), uuid4()
    rub, cny, usdt = (ExchangeCurrency(uuid4(), code) for code in ("RUB", "CNY", "USDT"))
    rate = ExchangeRate(Decimal("140"), Decimal("10"))
    cny_card = WalletExchangeRate(uuid4(), "Карта", rate)
    cny_cash = WalletExchangeRate(uuid4(), "Наличные", None)
    usdt_card = WalletExchangeRate(uuid4(), "Карта", rate)
    sources = WorkspaceExchangeSources(
        rub,
        [
            WalletExchangeSource(usdt, usdt_card),
            WalletExchangeSource(cny, cny_cash),
            WalletExchangeSource(cny, cny_card),
        ],
    )
    service = ExchangeRateService(InMemoryExchangeRateReader({(workspace_id, user_id): sources}))

    result = await service.get_rates(workspace_id, user_id)

    assert result.workspace_currency == rub
    assert [group.currency for group in result.currencies] == [cny, usdt]
    assert [group.wallets for group in result.currencies] == [[cny_card, cny_cash], [usdt_card]]


async def test_preserves_workspace_with_no_foreign_currency_wallets() -> None:
    workspace_id, user_id = uuid4(), uuid4()
    rub = ExchangeCurrency(uuid4(), "RUB")
    sources = WorkspaceExchangeSources(rub, [])
    service = ExchangeRateService(InMemoryExchangeRateReader({(workspace_id, user_id): sources}))

    result = await service.get_rates(workspace_id, user_id)

    assert result.workspace_currency == rub
    assert result.currencies == []


async def test_workspace_not_found_for_other_user() -> None:
    workspace_id, user_id = uuid4(), uuid4()
    sources = WorkspaceExchangeSources(ExchangeCurrency(uuid4(), "RUB"), [])
    service = ExchangeRateService(InMemoryExchangeRateReader({(workspace_id, user_id): sources}))

    with pytest.raises(NotFoundError):
        await service.get_rates(workspace_id, uuid4())
