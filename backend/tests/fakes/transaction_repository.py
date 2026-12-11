from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING
from uuid import UUID

from core.entities import CategoryType, DatedTopupLegRecord, LegRecord, TopupLegRecord, Transaction, TransactionLeg
from core.protocols.exchange_rate_history_reader import TopupHistoryBaseline
from core.schemas.tags import TagFilter
from tests.fakes.category_repository import InMemoryCategoryRepository

if TYPE_CHECKING:
    from tests.fakes.wallet_repository import InMemoryWalletRepository


@dataclass(frozen=True)
class _RateOnlyTopup:
    id: UUID
    wallet_id: UUID
    legs: tuple[TransactionLeg, ...]
    occurred_at: datetime
    exclude_from_analytics: bool
    workspace_id: UUID | None = None
    is_rate_only: bool = True
    tags: tuple[str, ...] = ()


class InMemoryTransactionRepository:
    """`type` операции у настоящего репозитория вычисляется JOIN'ом с `categories.type` (см. design.md),
    поэтому fake-репозиторий получает ссылку на `InMemoryCategoryRepository`, чтобы читать тип категории так же."""

    def __init__(
        self,
        categories: InMemoryCategoryRepository,
        wallets: InMemoryWalletRepository | None = None,
    ) -> None:
        self._categories = categories
        self._wallets = wallets
        self._transactions: dict[UUID, Transaction] = {}
        self._rate_only: dict[UUID, _RateOnlyTopup] = {}
        categories.register_linked_expense_reader(self._has_linked_expenses)

    def bind_wallets(self, wallets: InMemoryWalletRepository) -> None:
        self._wallets = wallets

    def rate_only_ids(self) -> set[UUID]:
        return set(self._rate_only)

    async def retain_topups_as_rate_only(self, workspace_id: UUID, wallet_ids: set[UUID]) -> None:
        to_convert: list[Transaction] = []
        for transaction in self._transactions.values():
            if transaction.workspace_id != workspace_id or transaction.wallet_id not in wallet_ids:
                continue
            category = await self._categories.get_by_id(transaction.category_id, workspace_id)
            if category is not None and category.type is CategoryType.INCOME:
                to_convert.append(transaction)
        for transaction in to_convert:
            del self._transactions[transaction.id]
            self._rate_only[transaction.id] = _RateOnlyTopup(
                id=transaction.id,
                wallet_id=transaction.wallet_id,
                legs=transaction.legs,
                occurred_at=transaction.occurred_at,
                exclude_from_analytics=transaction.exclude_from_analytics,
                workspace_id=None,
                is_rate_only=True,
                tags=(),
            )

    def delete_workspace_transactions(self, workspace_id: UUID, wallet_ids: set[UUID] | None = None) -> None:
        to_delete = [
            tx_id
            for tx_id, tx in self._transactions.items()
            if tx.workspace_id == workspace_id and (wallet_ids is None or tx.wallet_id in wallet_ids)
        ]
        for tx_id in to_delete:
            del self._transactions[tx_id]

    def delete_for_wallets(self, wallet_ids: set[UUID]) -> None:
        for tx_id in [tid for tid, tx in self._transactions.items() if tx.wallet_id in wallet_ids]:
            del self._transactions[tx_id]
        for ro_id in [rid for rid, ro in self._rate_only.items() if ro.wallet_id in wallet_ids]:
            del self._rate_only[ro_id]

    def _has_linked_expenses(self, category_id: UUID, workspace_id: UUID) -> bool:
        return any(
            expense is not None and expense.workspace_id == workspace_id and expense.category_id == category_id
            for topup in self._transactions.values()
            if topup.linked_expense_id is not None
            for expense in (self._transactions.get(topup.linked_expense_id),)
        )

    async def _usage_window(self, workspace_id: UUID) -> tuple[datetime, datetime] | None:
        expense_dates: list[datetime] = []
        for transaction in self._transactions.values():
            if transaction.workspace_id != workspace_id:
                continue
            category = await self._categories.get_by_id(transaction.category_id, workspace_id)
            if category is not None and category.type is CategoryType.EXPENSE:
                expense_dates.append(transaction.occurred_at)
        if not expense_dates:
            return None
        start = min(expense_dates).replace(hour=0, minute=0, second=0, microsecond=0)
        until = max(expense_dates).replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        return start, until

    async def _shared_topups(
        self, workspace_id: UUID
    ) -> tuple[list[_RateOnlyTopup], tuple[datetime, datetime] | None]:
        window = await self._usage_window(workspace_id)
        if window is None:
            return [], None
        usage_start, usage_until = window
        linked_wallets = self._wallets.linked_wallet_ids(workspace_id) if self._wallets is not None else None
        result: list[_RateOnlyTopup] = []
        for transaction in self._transactions.values():
            if linked_wallets is not None:
                if transaction.wallet_id not in linked_wallets:
                    continue
            elif transaction.workspace_id != workspace_id:
                continue
            if not (usage_start <= transaction.occurred_at < usage_until):
                continue
            category = await self._categories.get_by_id(transaction.category_id, transaction.workspace_id)
            if category is None or category.type is not CategoryType.INCOME:
                continue
            result.append(
                _RateOnlyTopup(
                    id=transaction.id,
                    wallet_id=transaction.wallet_id,
                    legs=transaction.legs,
                    occurred_at=transaction.occurred_at,
                    exclude_from_analytics=transaction.exclude_from_analytics,
                    workspace_id=transaction.workspace_id,
                    is_rate_only=False,
                    tags=transaction.tags,
                )
            )
        if linked_wallets is not None:
            for rate_only in self._rate_only.values():
                if rate_only.wallet_id not in linked_wallets:
                    continue
                if not (usage_start <= rate_only.occurred_at < usage_until):
                    continue
                result.append(rate_only)
        return result, window

    async def _filter(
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
    ) -> list[Transaction]:
        result = []
        for transaction in self._transactions.values():
            if transaction.workspace_id != workspace_id:
                continue
            if wallet_id is not None and transaction.wallet_id != wallet_id:
                continue
            if category_id is not None and transaction.category_id != category_id:
                continue
            if type is not None:
                category = await self._categories.get_by_id(transaction.category_id, workspace_id)
                if category is None or category.type != type:
                    continue
            if date_from is not None and transaction.occurred_at < date_from:
                continue
            if date_to is not None and transaction.occurred_at > date_to:
                continue
            if wallet_ids is not None and transaction.wallet_id not in wallet_ids:
                continue
            if category_ids is not None and transaction.category_id not in category_ids:
                continue
            if comment_query and comment_query.lower() not in (transaction.comment or "").lower():
                continue
            if tag_filter is not None and not tag_filter.matches(transaction.tags):
                continue
            result.append(transaction)
        return result

    async def add(self, transaction: Transaction) -> Transaction:
        self._transactions[transaction.id] = transaction
        return transaction

    async def get_by_id(self, transaction_id: UUID, workspace_id: UUID) -> Transaction | None:
        transaction = self._transactions.get(transaction_id)
        return transaction if transaction is not None and transaction.workspace_id == workspace_id else None

    async def list_linked_topups(self, workspace_id: UUID, expense_ids: Sequence[UUID]) -> dict[UUID, Transaction]:
        linked = {}
        for transaction in self._transactions.values():
            if transaction.workspace_id != workspace_id:
                continue
            expense_id = transaction.linked_expense_id
            if expense_id is not None and expense_id in expense_ids:
                linked[expense_id] = transaction
        return linked

    async def list_tags(self, workspace_id: UUID, *, type: CategoryType | None = None) -> list[str]:
        found: set[str] = set()
        for transaction in self._transactions.values():
            if transaction.workspace_id != workspace_id:
                continue
            if type is not None:
                category = await self._categories.get_by_id(transaction.category_id, workspace_id)
                if category is None or category.type is not type:
                    continue
            found.update(transaction.tags)
        return sorted(found)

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
    ) -> list[LegRecord]:
        records = []
        for transaction in self._transactions.values():
            if transaction.linked_expense_id is not None:
                continue
            if transaction.exclude_from_analytics and not include_excluded:
                continue
            if transaction.workspace_id != workspace_id:
                continue
            if date_from is not None and transaction.occurred_at < date_from:
                continue
            if date_to is not None and transaction.occurred_at > date_to:
                continue
            if wallet_id is not None and transaction.wallet_id != wallet_id:
                continue
            if category_id is not None and transaction.category_id != category_id:
                continue
            if wallet_ids is not None and transaction.wallet_id not in wallet_ids:
                continue
            if category_ids is not None and transaction.category_id not in category_ids:
                continue
            if tag_filter is not None and not tag_filter.matches(transaction.tags):
                continue
            category = await self._categories.get_by_id(transaction.category_id, workspace_id)
            if category is None:
                continue
            if type is not None and category.type != type:
                continue
            for leg in transaction.legs:
                if currency_id is not None and leg.currency_id != currency_id:
                    continue
                records.append(
                    LegRecord(
                        wallet_id=transaction.wallet_id,
                        category_id=transaction.category_id,
                        currency_id=leg.currency_id,
                        amount=leg.amount,
                        category_type=category.type,
                        occurred_at=transaction.occurred_at,
                    )
                )
        return records

    async def list_topup_legs_for_rates(
        self,
        workspace_id: UUID,
        *,
        wallet_id: UUID | None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        include_excluded: bool = True,
    ) -> list[TopupLegRecord]:
        topups, _ = await self._shared_topups(workspace_id)
        records = []
        for topup in topups:
            if wallet_id is not None and topup.wallet_id != wallet_id:
                continue
            if date_from is not None and topup.occurred_at < date_from:
                continue
            if date_to is not None and topup.occurred_at > date_to:
                continue
            if topup.exclude_from_analytics and not include_excluded:
                continue
            for leg in topup.legs:
                records.append(TopupLegRecord(transaction_id=topup.id, currency_id=leg.currency_id, amount=leg.amount))
        return records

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
    ) -> list[DatedTopupLegRecord]:
        topups, window = await self._shared_topups(workspace_id)
        if window is None:
            return []
        _, usage_until = window
        matching: list[_RateOnlyTopup] = []
        prior: dict[UUID, _RateOnlyTopup] = {}
        for topup in topups:
            if tag_filter is not None and tag_filter.is_active:
                if topup.is_rate_only or topup.workspace_id != workspace_id or not tag_filter.matches(topup.tags):
                    continue
            if wallet_ids is not None and topup.wallet_id not in wallet_ids:
                continue
            if date_to is not None and topup.occurred_at > date_to:
                continue
            if topup.exclude_from_analytics and not include_excluded:
                continue
            if date_from is None or topup.occurred_at >= date_from:
                matching.append(topup)
                continue
            if baseline is None or usage_until <= date_from:
                continue
            wallet_currency_id = baseline.wallet_currencies.get(topup.wallet_id)
            positive_currencies = {leg.currency_id for leg in topup.legs if leg.amount > 0}
            required_currencies = {wallet_currency_id, baseline.workspace_currency_id}
            if not required_currencies.issubset(positive_currencies):
                continue
            existing = prior.get(topup.wallet_id)
            if existing is None or (topup.occurred_at, topup.id) > (existing.occurred_at, existing.id):
                prior[topup.wallet_id] = topup
        return [
            DatedTopupLegRecord(
                wallet_id=topup.wallet_id,
                transaction_id=topup.id,
                currency_id=leg.currency_id,
                amount=leg.amount,
                occurred_at=topup.occurred_at,
            )
            for topup in [*matching, *prior.values()]
            for leg in topup.legs
        ]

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
    ) -> list[Transaction]:
        items = sorted(
            await self._filter(
                workspace_id,
                wallet_id=wallet_id,
                category_id=category_id,
                type=type,
                date_from=date_from,
                wallet_ids=wallet_ids,
                category_ids=category_ids,
                comment_query=comment_query,
                tag_filter=tag_filter,
                date_to=date_to,
            ),
            key=lambda transaction: (transaction.occurred_at, transaction.id),
            reverse=True,
        )
        return items[offset : offset + limit]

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
    ) -> int:
        return len(
            await self._filter(
                workspace_id,
                wallet_id=wallet_id,
                category_id=category_id,
                type=type,
                date_from=date_from,
                wallet_ids=wallet_ids,
                category_ids=category_ids,
                comment_query=comment_query,
                tag_filter=tag_filter,
                date_to=date_to,
            )
        )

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
    ) -> Transaction | None:
        transaction = self._transactions.get(transaction_id)
        if transaction is None or transaction.workspace_id != workspace_id:
            return None
        updated = transaction.model_copy(
            update={
                "wallet_id": wallet_id,
                "category_id": category_id,
                "legs": tuple(legs),
                "occurred_at": occurred_at,
                "comment": comment,
                "tags": tuple(tags),
                "updated_at": now,
                "exclude_from_analytics": exclude_from_analytics,
            }
        )
        self._transactions[transaction_id] = updated
        return updated

    async def lock_operations(self, workspace_id: UUID, ids: Sequence[UUID]) -> None:
        pass

    async def move_operations(self, workspace_id: UUID, ids: Sequence[UUID], category_id: UUID, now: datetime) -> None:
        for transaction_id in ids:
            operation = await self.get_by_id(transaction_id, workspace_id)
            if operation is not None:
                self._transactions[transaction_id] = operation.model_copy(
                    update={"category_id": category_id, "updated_at": now}
                )

    async def set_operations_tags(
        self,
        workspace_id: UUID,
        updates: Mapping[UUID, Sequence[str]],
        now: datetime,
        *,
        sync_linked_topups: bool = False,
    ) -> None:
        for operation_id, operation_tags in updates.items():
            tags_tuple = tuple(operation_tags)
            operation = await self.get_by_id(operation_id, workspace_id)
            if operation is not None:
                self._transactions[operation_id] = operation.model_copy(update={"tags": tags_tuple, "updated_at": now})
            if sync_linked_topups:
                linked = (await self.list_linked_topups(workspace_id, [operation_id])).get(operation_id)
                if linked is not None:
                    self._transactions[linked.id] = linked.model_copy(update={"tags": tags_tuple, "updated_at": now})

    async def delete(self, transaction_id: UUID, workspace_id: UUID) -> bool:
        transaction = self._transactions.get(transaction_id)
        if transaction is None or transaction.workspace_id != workspace_id:
            return False
        for linked in (await self.list_linked_topups(workspace_id, [transaction_id])).values():
            del self._transactions[linked.id]
        del self._transactions[transaction_id]
        return True

    async def references_wallet(self, wallet_id: UUID) -> bool:
        return any(tx.wallet_id == wallet_id for tx in self._transactions.values()) or any(
            ro.wallet_id == wallet_id for ro in self._rate_only.values()
        )

    async def references_category(self, category_id: UUID) -> bool:
        """Аналогично `references_wallet`, но для `ON DELETE RESTRICT` `transactions.category_id`."""
        return any(transaction.category_id == category_id for transaction in self._transactions.values())
