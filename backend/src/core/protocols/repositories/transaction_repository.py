from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Protocol
from uuid import UUID

from core.entities import CategoryType, LegRecord, TopupLegRecord, Transaction, TransactionLeg
from core.protocols.exchange_rate_history_reader import ExchangeRateHistoryReader
from core.schemas.tags import TagFilter


class ExpenseEquivalentReader(ExchangeRateHistoryReader, Protocol):
    async def list_linked_topups(self, workspace_id: UUID, expense_ids: Sequence[UUID]) -> dict[UUID, Transaction]: ...


class TransactionRepository(ExpenseEquivalentReader, Protocol):
    async def add(self, transaction: Transaction) -> Transaction: ...

    async def get_by_id(self, transaction_id: UUID, workspace_id: UUID) -> Transaction | None: ...

    # Объявлены раньше `list`/`count`: имя `list` внутри тела класса начинает ссылаться на одноимённый метод
    # сразу после его определения (см. тот же приём и комментарий в `repositories/transaction.py` и
    # `tests/fakes/transaction_repository.py`), поэтому bare-аннотация `-> list[LegRecord]` ниже перестала бы
    # резолвиться к встроенному generic-типу, если бы шла после `async def list(...)`.
    async def list_legs_for_analytics(
        self,
        workspace_id: UUID,
        *,
        date_from: datetime | None,
        date_to: datetime | None,
        wallet_id: UUID | None,
        category_id: UUID | None,
        currency_id: UUID | None,
        type: CategoryType | None,
        wallet_ids: Sequence[UUID] | None = None,
        category_ids: Sequence[UUID] | None = None,
        include_excluded: bool = False,
        tag_filter: TagFilter | None = None,
    ) -> list[LegRecord]: ...

    async def list_topup_legs_for_rates(
        self,
        workspace_id: UUID,
        *,
        wallet_id: UUID | None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        include_excluded: bool = True,
    ) -> list[TopupLegRecord]: ...

    async def list(
        self,
        workspace_id: UUID,
        *,
        wallet_id: UUID | None,
        category_id: UUID | None,
        type: CategoryType | None,
        date_from: datetime | None,
        date_to: datetime | None,
        wallet_ids: Sequence[UUID] | None = None,
        category_ids: Sequence[UUID] | None = None,
        comment_query: str | None = None,
        tag_filter: TagFilter | None = None,
        limit: int,
        offset: int,
    ) -> list[Transaction]: ...

    async def count(
        self,
        workspace_id: UUID,
        *,
        wallet_id: UUID | None,
        category_id: UUID | None,
        type: CategoryType | None,
        date_from: datetime | None,
        date_to: datetime | None,
        wallet_ids: Sequence[UUID] | None = None,
        category_ids: Sequence[UUID] | None = None,
        comment_query: str | None = None,
        tag_filter: TagFilter | None = None,
    ) -> int: ...

    async def update(
        self,
        transaction_id: UUID,
        workspace_id: UUID,
        *,
        wallet_id: UUID,
        category_id: UUID,
        legs: Sequence[TransactionLeg],
        occurred_at: datetime,
        comment: str | None,
        now: datetime,
        exclude_from_analytics: bool = False,
        tags: Sequence[str] = (),
    ) -> Transaction | None: ...

    async def lock_operations(self, workspace_id: UUID, ids: Sequence[UUID]) -> None: ...

    async def move_operations(
        self, workspace_id: UUID, ids: Sequence[UUID], category_id: UUID, now: datetime
    ) -> None: ...

    async def set_operations_tags(
        self,
        workspace_id: UUID,
        updates: Mapping[UUID, Sequence[str]],
        now: datetime,
        *,
        sync_linked_topups: bool = False,
    ) -> None: ...

    async def delete(self, transaction_id: UUID, workspace_id: UUID) -> bool: ...

    async def references_wallet(self, wallet_id: UUID) -> bool: ...
