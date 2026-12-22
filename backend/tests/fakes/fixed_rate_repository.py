from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from core.entities import FixedRate
from core.schemas import FixedRateFilters, FixedRateObservation

from .wallet_repository import InMemoryWalletRepository


class InMemoryFixedRateRepository:
    def __init__(self, wallets: InMemoryWalletRepository) -> None:
        self._wallets = wallets
        self._rates: dict[UUID, FixedRate] = {}

    async def add(self, rate: FixedRate) -> FixedRate:
        self._rates[rate.id] = rate
        return rate

    async def get_by_id(self, rate_id: UUID, workspace_id: UUID) -> FixedRate | None:
        rate = self._rates.get(rate_id)
        if rate is None or await self._wallets.get_by_id(rate.wallet_id, workspace_id) is None:
            return None
        return rate

    async def list(
        self, workspace_id: UUID, filters: FixedRateFilters, *, limit: int, offset: int
    ) -> tuple[list[FixedRate], int]:
        matching: list[FixedRate] = []
        for rate in self._rates.values():
            wallet = await self._wallets.get_by_id(rate.wallet_id, workspace_id)
            if wallet is None:
                continue
            if filters.wallet_id is not None and filters.wallet_id != wallet.id:
                continue
            if filters.source_currency_id is not None and filters.source_currency_id != wallet.currency_id:
                continue
            if filters.target_currency_id is not None and filters.target_currency_id != rate.target_currency_id:
                continue
            if filters.date_from is not None and rate.occurred_at < filters.date_from:
                continue
            if filters.date_to is not None and rate.occurred_at > filters.date_to:
                continue
            matching.append(rate)
        matching.sort(key=lambda rate: (rate.occurred_at, rate.id), reverse=True)
        return matching[offset : offset + limit], len(matching)

    async def read_target(
        self,
        workspace_id: UUID,
        target_currency_id: UUID,
        *,
        wallet_id: UUID | None,
        date_from: datetime | None,
        date_to: datetime | None,
    ) -> Sequence[FixedRateObservation] | None:
        available = False
        observations = []
        baseline: dict[UUID, FixedRateObservation] = {}
        for rate in sorted(self._rates.values(), key=lambda rate: (rate.occurred_at, rate.id)):
            if rate.target_currency_id != target_currency_id:
                continue
            if await self._wallets.get_by_id(rate.wallet_id, workspace_id) is None:
                continue
            available = True
            if wallet_id is not None and rate.wallet_id != wallet_id:
                continue
            if date_to is not None and rate.occurred_at > date_to:
                continue
            point = FixedRateObservation(
                id=rate.id, wallet_id=rate.wallet_id, rate=rate.rate, occurred_at=rate.occurred_at
            )
            if date_from is not None and rate.occurred_at < date_from:
                baseline[rate.wallet_id] = point
            else:
                observations.append(point)
        return [*baseline.values(), *observations] if available else None

    async def update(self, rate: FixedRate, workspace_id: UUID) -> FixedRate | None:
        if await self.get_by_id(rate.id, workspace_id) is None:
            return None
        self._rates[rate.id] = rate
        return rate

    async def delete(self, rate_id: UUID, workspace_id: UUID) -> bool:
        if await self.get_by_id(rate_id, workspace_id) is None:
            return False
        del self._rates[rate_id]
        return True

    async def references_wallet(self, wallet_id: UUID) -> bool:
        return any(rate.wallet_id == wallet_id for rate in self._rates.values())

    def delete_for_wallets(self, wallet_ids: set[UUID]) -> None:
        for rate_id in [rid for rid, rate in self._rates.items() if rate.wallet_id in wallet_ids]:
            del self._rates[rate_id]
