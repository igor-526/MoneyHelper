from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from core.entities import DatedTopupLegRecord
from core.entities.fixed_rate import FixedRateObservation
from core.schemas.tags import TagFilter


@dataclass(frozen=True)
class TopupHistoryBaseline:
    workspace_currency_id: UUID
    wallet_currencies: dict[UUID, UUID]


class ExchangeRateHistoryReader(Protocol):
    async def list_dated_topup_legs(
        self,
        workspace_id: UUID,
        *,
        date_from: datetime | None,
        date_to: datetime | None,
        include_excluded: bool = False,
        wallet_ids: Sequence[UUID] | None = None,
        baseline: TopupHistoryBaseline | None = None,
        tag_filter: TagFilter | None = None,
    ) -> list[DatedTopupLegRecord]: ...


class FixedRateHistoryReader(Protocol):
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
