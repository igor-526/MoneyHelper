from datetime import datetime
from decimal import Decimal
from uuid import UUID

from core.entities.fixed_rate import FixedRate
from core.exceptions import ClientError, NotFoundError
from core.protocols import IdGenerator, WorkspaceCurrencyReader
from core.protocols.fixed_rate import (
    FixedRateCurrencyLookup,
    FixedRateFilters,
    FixedRateRepository,
    FixedRateWalletReader,
)

NOT_FOUND_MESSAGE = "Ручной курс не найден"
WALLET_NOT_FOUND_MESSAGE = "Кошелёк не найден"


class FixedRateService:
    def __init__(
        self,
        rates: FixedRateRepository,
        wallets: FixedRateWalletReader,
        workspaces: WorkspaceCurrencyReader,
        currencies: FixedRateCurrencyLookup,
        ids: IdGenerator,
    ) -> None:
        self._rates = rates
        self._wallets = wallets
        self._workspaces = workspaces
        self._currencies = currencies
        self._ids = ids

    async def create(
        self,
        workspace_id: UUID,
        *,
        wallet_id: UUID,
        target_currency_id: UUID,
        rate: Decimal,
        occurred_at: datetime,
    ) -> FixedRate:
        await self._validate_pair(workspace_id, wallet_id, target_currency_id)
        return await self._rates.add(
            FixedRate(
                id=self._ids.new(),
                wallet_id=wallet_id,
                target_currency_id=target_currency_id,
                rate=rate,
                occurred_at=occurred_at,
            )
        )

    async def list(
        self, workspace_id: UUID, filters: FixedRateFilters, *, limit: int, offset: int
    ) -> tuple[list[FixedRate], int]:
        if filters.date_from is not None and filters.date_to is not None and filters.date_from > filters.date_to:
            raise ClientError("date_from не может быть позже date_to")
        if filters.wallet_id is not None and await self._wallets.get_by_id(filters.wallet_id, workspace_id) is None:
            raise NotFoundError(WALLET_NOT_FOUND_MESSAGE)
        return await self._rates.list(workspace_id, filters, limit=limit, offset=offset)

    async def update(
        self,
        workspace_id: UUID,
        rate_id: UUID,
        *,
        wallet_id: UUID,
        target_currency_id: UUID,
        rate: Decimal,
        occurred_at: datetime,
    ) -> FixedRate:
        if await self._rates.get_by_id(rate_id, workspace_id) is None:
            raise NotFoundError(NOT_FOUND_MESSAGE)
        await self._validate_pair(workspace_id, wallet_id, target_currency_id)
        updated = await self._rates.update(
            FixedRate(
                id=rate_id,
                wallet_id=wallet_id,
                target_currency_id=target_currency_id,
                rate=rate,
                occurred_at=occurred_at,
            ),
            workspace_id,
        )
        if updated is None:
            raise NotFoundError(NOT_FOUND_MESSAGE)
        return updated

    async def delete(self, workspace_id: UUID, rate_id: UUID) -> None:
        if not await self._rates.delete(rate_id, workspace_id):
            raise NotFoundError(NOT_FOUND_MESSAGE)

    async def _validate_pair(self, workspace_id: UUID, wallet_id: UUID, target_currency_id: UUID) -> None:
        workspace_currency_id = await self._workspaces.get_currency_id(workspace_id, for_share=True)
        if workspace_currency_id is None:
            raise NotFoundError("Воркспейс не найден")
        wallet = await self._wallets.get_by_id(wallet_id, workspace_id, for_update=True)
        if wallet is None:
            raise NotFoundError(WALLET_NOT_FOUND_MESSAGE)
        if wallet.currency_id == target_currency_id:
            raise ClientError("Целевая валюта должна отличаться от валюты кошелька")
        if workspace_currency_id in (wallet.currency_id, target_currency_id):
            raise ClientError("Обе валюты ручного курса должны отличаться от основной валюты воркспейса")
        if await self._currencies.missing_ids([target_currency_id]):
            raise ClientError(f"Неизвестный target_currency_id: {target_currency_id}")
