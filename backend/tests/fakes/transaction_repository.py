from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from core.entities import CategoryType, DatedTopupLegRecord, LegRecord, TopupLegRecord, Transaction, TransactionLeg
from core.protocols.exchange_rate_history_reader import TopupHistoryBaseline
from tests.fakes.category_repository import InMemoryCategoryRepository


class InMemoryTransactionRepository:
    """`type` операции у настоящего репозитория вычисляется JOIN'ом с `categories.type` (см. design.md),
    поэтому fake-репозиторий получает ссылку на `InMemoryCategoryRepository`, чтобы читать тип категории так же."""

    def __init__(self, categories: InMemoryCategoryRepository) -> None:
        self._categories = categories
        self._transactions: dict[UUID, Transaction] = {}
        categories.register_linked_expense_reader(self._has_linked_expenses)

    def _has_linked_expenses(self, category_id: UUID, workspace_id: UUID) -> bool:
        return any(
            expense is not None and expense.workspace_id == workspace_id and expense.category_id == category_id
            for topup in self._transactions.values()
            if topup.linked_expense_id is not None
            for expense in (self._transactions.get(topup.linked_expense_id),)
        )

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
    ) -> list[Transaction]:
        # Метод объявлен раньше `list`/`count` в теле класса: имя `list` внутри тела класса начинает ссылаться
        # на одноимённый метод сразу после его определения, поэтому аннотация `-> list[Transaction]` ниже
        # перестала бы резолвиться к встроенному generic-типу, если бы шла после `async def list(...)`.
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

    # Объявлены раньше `list`/`count` — та же причина, что и у `_filter` выше.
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
        include_excluded: bool = False,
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
        include_excluded: bool = True,
    ) -> list[TopupLegRecord]:
        records = []
        for transaction in await self._filter(
            workspace_id,
            wallet_id=wallet_id,
            category_id=None,
            type=CategoryType.INCOME,
            date_from=None,
            date_to=None,
        ):
            if transaction.exclude_from_analytics and not include_excluded:
                continue
            for leg in transaction.legs:
                records.append(
                    TopupLegRecord(transaction_id=transaction.id, currency_id=leg.currency_id, amount=leg.amount)
                )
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
    ) -> list[DatedTopupLegRecord]:
        matching = []
        prior: dict[UUID, Transaction] = {}
        for transaction in await self._filter(
            workspace_id,
            wallet_id=None,
            category_id=None,
            type=CategoryType.INCOME,
            date_from=date_from if baseline is None else None,
            date_to=date_to,
            wallet_ids=wallet_ids,
        ):
            if transaction.exclude_from_analytics and not include_excluded:
                continue
            if baseline is None or date_from is None or transaction.occurred_at >= date_from:
                matching.append(transaction)
                continue
            wallet_currency_id = baseline.wallet_currencies.get(transaction.wallet_id)
            positive_currencies = {leg.currency_id for leg in transaction.legs if leg.amount > 0}
            required_currencies = {wallet_currency_id, baseline.workspace_currency_id}
            if not required_currencies.issubset(positive_currencies):
                continue
            existing = prior.get(transaction.wallet_id)
            if existing is None or (transaction.occurred_at, transaction.id) > (existing.occurred_at, existing.id):
                prior[transaction.wallet_id] = transaction
        return [
            DatedTopupLegRecord(
                wallet_id=transaction.wallet_id,
                transaction_id=transaction.id,
                currency_id=leg.currency_id,
                amount=leg.amount,
                occurred_at=transaction.occurred_at,
            )
            for transaction in [*matching, *prior.values()]
            for leg in transaction.legs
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
                "exclude_from_analytics": exclude_from_analytics,
                "updated_at": now,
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

    async def delete(self, transaction_id: UUID, workspace_id: UUID) -> bool:
        transaction = self._transactions.get(transaction_id)
        if transaction is None or transaction.workspace_id != workspace_id:
            return False
        for linked in (await self.list_linked_topups(workspace_id, [transaction_id])).values():
            del self._transactions[linked.id]
        del self._transactions[transaction_id]
        return True

    async def references_wallet(self, wallet_id: UUID) -> bool:
        return any(transaction.wallet_id == wallet_id for transaction in self._transactions.values())

    async def references_category(self, category_id: UUID) -> bool:
        """Аналогично `references_wallet`, но для `ON DELETE RESTRICT` `transactions.category_id`."""
        return any(transaction.category_id == category_id for transaction in self._transactions.values())
