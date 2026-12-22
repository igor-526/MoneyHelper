from collections.abc import Sequence
from datetime import datetime
from typing import Protocol
from uuid import UUID

from core.entities import FixedRate
from core.schemas import FixedRateFilters, FixedRateObservation


class FixedRateHistoryReaderProtocol(Protocol):
    async def read_target(
        self,
        workspace_id: UUID,
        target_currency_id: UUID,
        *,
        wallet_id: UUID | None,
        date_from: datetime | None,
        date_to: datetime | None,
    ) -> Sequence[FixedRateObservation] | None:
        """Возвращает None, если такой целевой валюты нет во всей истории воркспейса."""
        ...


class FixedRateRepositoryProtocol(Protocol):
    async def add(self, rate: FixedRate) -> FixedRate: ...

    async def get_by_id(self, rate_id: UUID, workspace_id: UUID) -> FixedRate | None: ...

    async def list(
        self, workspace_id: UUID, filters: FixedRateFilters, *, limit: int, offset: int
    ) -> tuple[list[FixedRate], int]: ...

    async def update(self, rate: FixedRate, workspace_id: UUID) -> FixedRate | None: ...

    async def delete(self, rate_id: UUID, workspace_id: UUID) -> bool: ...
