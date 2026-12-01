from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from core.entities import Wallet
from core.entities.fixed_rate import FixedRate


@dataclass(frozen=True, kw_only=True)
class FixedRateFilters:
    wallet_id: UUID | None = None
    source_currency_id: UUID | None = None
    target_currency_id: UUID | None = None
    date_from: datetime | None = None
    date_to: datetime | None = None


class FixedRateRepository(Protocol):
    async def add(self, rate: FixedRate) -> FixedRate: ...

    async def get_by_id(self, rate_id: UUID, workspace_id: UUID) -> FixedRate | None: ...

    async def list(
        self, workspace_id: UUID, filters: FixedRateFilters, *, limit: int, offset: int
    ) -> tuple[list[FixedRate], int]: ...

    async def update(self, rate: FixedRate, workspace_id: UUID) -> FixedRate | None: ...

    async def delete(self, rate_id: UUID, workspace_id: UUID) -> bool: ...


class FixedRateWalletReader(Protocol):
    async def get_by_id(self, wallet_id: UUID, workspace_id: UUID, *, for_update: bool = False) -> Wallet | None: ...


class FixedRateCurrencyLookup(Protocol):
    async def missing_ids(self, currency_ids: Sequence[UUID]) -> set[UUID]: ...
