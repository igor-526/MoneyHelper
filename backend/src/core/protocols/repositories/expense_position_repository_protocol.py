from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Protocol
from uuid import UUID

from core.entities import CategoryType, ExpensePosition
from core.schemas import PositionAggregateRecord, TagFilter


class ExpensePositionRepositoryProtocol(Protocol):
    async def list_by_transaction_ids(
        self, workspace_id: UUID, transaction_ids: Sequence[UUID]
    ) -> dict[UUID, tuple[ExpensePosition, ...]]: ...

    async def resolve_product_ids(self, workspace_id: UUID, names: Sequence[str]) -> dict[str, UUID]: ...

    async def replace(
        self,
        transaction_id: UUID,
        product_ids: Mapping[str, UUID],
        previous: Sequence[ExpensePosition],
        positions: Sequence[ExpensePosition],
    ) -> None: ...


class ExpensePositionAnalyticsReaderProtocol(Protocol):
    async def aggregate_for_analytics(
        self,
        workspace_id: UUID,
        product_ids: Sequence[UUID],
        *,
        date_from: datetime | None,
        date_to: datetime | None,
        wallet_ids: Sequence[UUID] | None = None,
        category_ids: Sequence[UUID] | None = None,
        include_excluded: bool = False,
        tag_filter: TagFilter | None = None,
        type: CategoryType = CategoryType.EXPENSE,
    ) -> list[PositionAggregateRecord]: ...
