from collections import defaultdict
from uuid import UUID

from core.exceptions import NotFoundError
from core.protocols.repositories import ExchangeRateReaderProtocol
from core.schemas import CurrencyExchangeRates, ExchangeCurrency, WalletExchangeRate, WorkspaceExchangeRates


class ExchangeRateService:
    def __init__(self, reader: ExchangeRateReaderProtocol) -> None:
        self._reader = reader

    async def get_rates(self, workspace_id: UUID, user_id: UUID) -> WorkspaceExchangeRates:
        result = await self._reader.read_sources(workspace_id, user_id)
        if result is None:
            raise NotFoundError("Воркспейс не найден")
        grouped: dict[ExchangeCurrency, list[WalletExchangeRate]] = defaultdict(list)
        for source in result.sources:
            grouped[source.currency].append(source.wallet)
        return WorkspaceExchangeRates(
            workspace_currency=result.workspace_currency,
            currencies=[
                CurrencyExchangeRates(
                    currency=currency,
                    wallets=sorted(grouped[currency], key=lambda wallet: (wallet.name, wallet.id)),
                )
                for currency in sorted(grouped, key=lambda currency: currency.code)
            ],
        )
