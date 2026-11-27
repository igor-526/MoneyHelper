from collections.abc import Sequence
from datetime import datetime
from typing import Protocol
from uuid import UUID

from core.entities import DatedTopupLegRecord


class ExchangeRateHistoryReader(Protocol):
    async def list_dated_topup_legs(
        self,
        workspace_id: UUID,
        *,
        date_from: datetime | None,
        date_to: datetime | None,
        include_excluded: bool = False,
        wallet_ids: Sequence[UUID] | None = None,
    ) -> list[DatedTopupLegRecord]: ...
