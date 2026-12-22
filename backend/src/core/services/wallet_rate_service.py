from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from core.exceptions import NotFoundError
from core.protocols.repositories import (
    WalletByIdReaderProtocol,
    WorkspaceCurrencyReaderProtocol,
)
from core.schemas import RATE_DECIMAL_PLACES, WalletRate

from .rate_averaging_service import RateAveragingService

WALLET_NOT_FOUND_MESSAGE = "Кошелёк не найден"
RATE_QUANTUM = Decimal(1).scaleb(-RATE_DECIMAL_PLACES)


class WalletRateService:
    def __init__(
        self,
        wallets: WalletByIdReaderProtocol,
        workspaces: WorkspaceCurrencyReaderProtocol,
        rates: RateAveragingService,
    ) -> None:
        self._wallets = wallets
        self._workspaces = workspaces
        self._rates = rates

    async def get_wallet_rate(self, wallet_id: UUID, workspace_id: UUID) -> WalletRate:
        wallet = await self._wallets.get_by_id(wallet_id, workspace_id)
        workspace_currency_id = await self._workspaces.get_currency_id(workspace_id)
        if wallet is None or workspace_currency_id is None:
            raise NotFoundError(WALLET_NOT_FOUND_MESSAGE)
        if wallet.currency_id == workspace_currency_id:
            return WalletRate(
                workspace_currency_id=workspace_currency_id,
                wallet_currency_id=wallet.currency_id,
                rate=Decimal(1).quantize(RATE_QUANTUM),
            )
        rates = await self._rates.average_rates(
            workspace_id, workspace_currency_id, {wallet.currency_id}, wallet_id=wallet_id
        )
        rate = rates.get(wallet.currency_id)
        if rate is not None:
            rate = rate.quantize(RATE_QUANTUM, rounding=ROUND_HALF_UP)
        return WalletRate(
            workspace_currency_id=workspace_currency_id, wallet_currency_id=wallet.currency_id, rate=rate
        )
