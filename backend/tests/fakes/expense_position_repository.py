from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from core.entities import CategoryType, ExpensePosition
from core.protocols.repositories import (
    CategoryByIdReaderProtocol,
    TransactionByIdReaderProtocol,
    WalletCurrencyReaderProtocol,
)
from core.schemas import PositionAggregateRecord, TagFilter


class InMemoryExpensePositionRepository:
    def __init__(
        self,
        transactions: TransactionByIdReaderProtocol,
        categories: CategoryByIdReaderProtocol | None = None,
        wallets: WalletCurrencyReaderProtocol | None = None,
    ) -> None:
        self._transactions = transactions
        self._categories = categories
        self._wallets = wallets
        self._positions: dict[UUID, tuple[ExpensePosition, ...]] = {}
        self._product_ids: dict[UUID, tuple[UUID, ...]] = {}
        self.products: dict[tuple[UUID, str], UUID] = {}

    async def list_by_transaction_ids(
        self, workspace_id: UUID, transaction_ids: Sequence[UUID]
    ) -> dict[UUID, tuple[ExpensePosition, ...]]:
        result = {}
        for transaction_id in transaction_ids:
            if transaction_id not in self._positions:
                continue
            if await self._transactions.get_by_id(transaction_id, workspace_id) is not None:
                result[transaction_id] = self._positions[transaction_id]
        return result

    async def resolve_product_ids(self, workspace_id: UUID, names: Sequence[str]) -> dict[str, UUID]:
        return {name: self.products.setdefault((workspace_id, name), uuid4()) for name in names}

    async def replace(
        self,
        transaction_id: UUID,
        product_ids: Mapping[str, UUID],
        previous: Sequence[ExpensePosition],
        positions: Sequence[ExpensePosition],
    ) -> None:
        self._positions[transaction_id] = tuple(positions)
        self._product_ids[transaction_id] = tuple(product_ids[position.name] for position in positions)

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
    ) -> list[PositionAggregateRecord]:
        if not product_ids or self._categories is None or self._wallets is None:
            return []
        selected = set(product_ids)
        currency_by_wallet = await self._wallets.get_currency_id_by_wallet(workspace_id)
        totals: dict[tuple[date, UUID, str | None], list[Decimal | int]] = defaultdict(
            lambda: [Decimal("0"), Decimal("0"), 0]
        )
        stored = getattr(self._transactions, "_transactions", {})
        for transaction in stored.values():
            if transaction.workspace_id != workspace_id:
                continue
            if transaction.linked_expense_id is not None:
                continue
            if transaction.exclude_from_analytics and not include_excluded:
                continue
            if date_from is not None and transaction.occurred_at < date_from:
                continue
            if date_to is not None and transaction.occurred_at > date_to:
                continue
            if wallet_ids is not None and transaction.wallet_id not in wallet_ids:
                continue
            if category_ids is not None and transaction.category_id not in category_ids:
                continue
            if tag_filter is not None and not tag_filter.matches(transaction.tags):
                continue
            category = await self._categories.get_by_id(transaction.category_id, workspace_id)
            if category is None or category.type != type:
                continue
            currency_id = currency_by_wallet.get(transaction.wallet_id)
            if currency_id is None:
                continue
            positions = self._positions.get(transaction.id, ())
            product_ids_for_tx = self._product_ids.get(transaction.id, ())
            for position, product_id in zip(positions, product_ids_for_tx, strict=False):
                if product_id not in selected:
                    continue
                key = (transaction.occurred_at.date(), currency_id, position.unit)
                bucket = totals[key]
                bucket[0] += position.amount
                bucket[1] += position.quantity
                bucket[2] += 1
        return [
            PositionAggregateRecord(
                day=day,
                currency_id=currency_id,
                unit=unit,
                amount=Decimal(amount),
                quantity=Decimal(quantity),
                position_count=int(count),
            )
            for (day, currency_id, unit), (amount, quantity, count) in totals.items()
        ]
