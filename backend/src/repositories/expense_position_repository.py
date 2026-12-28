from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from itertools import batched
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import bindparam, insert, select
from sqlalchemy import delete as sa_delete
from sqlalchemy import update as sa_update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from core.entities import ExpensePosition
from models import expense_positions, products, transactions

_WRITE_BATCH_SIZE = 500


class ExpensePositionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_by_transaction_ids(
        self, workspace_id: UUID, transaction_ids: Sequence[UUID]
    ) -> dict[UUID, tuple[ExpensePosition, ...]]:
        if not transaction_ids:
            return {}
        query = (
            select(expense_positions)
            .join(transactions, transactions.c.id == expense_positions.c.transaction_id)
            .where(
                transactions.c.workspace_id == workspace_id, expense_positions.c.transaction_id.in_(transaction_ids)
            )
            .order_by(expense_positions.c.transaction_id, expense_positions.c.ordinal)
        )
        grouped: dict[UUID, list[ExpensePosition]] = defaultdict(list)
        for row in await self._session.execute(query):
            grouped[row.transaction_id].append(
                ExpensePosition(id=row.id, name=row.name, quantity=row.quantity, unit=row.unit, amount=row.amount)
            )
        return {transaction_id: tuple(positions) for transaction_id, positions in grouped.items()}

    async def resolve_product_ids(self, workspace_id: UUID, names: Sequence[str]) -> dict[str, UUID]:
        names = list(dict.fromkeys(names))
        now = datetime.now(UTC)
        for batch in batched(names, _WRITE_BATCH_SIZE, strict=False):
            rows = [{"id": uuid4(), "workspace_id": workspace_id, "name": name, "created_at": now} for name in batch]
            await self._session.execute(
                pg_insert(products).values(rows).on_conflict_do_nothing(index_elements=["workspace_id", "name"])
            )
        resolved: dict[str, UUID] = {}
        for batch in batched(names, _WRITE_BATCH_SIZE, strict=False):
            query = select(products.c.name, products.c.id).where(
                products.c.workspace_id == workspace_id, products.c.name.in_(batch)
            )
            resolved.update({row.name: row.id for row in await self._session.execute(query)})
        return resolved

    async def replace(
        self,
        transaction_id: UUID,
        product_ids: Mapping[str, UUID],
        previous: Sequence[ExpensePosition],
        positions: Sequence[ExpensePosition],
    ) -> None:
        previous_ids = {item.id for item in previous}
        kept_ids = {item.id for item in positions}
        for removed in batched(previous_ids - kept_ids, _WRITE_BATCH_SIZE, strict=False):
            await self._session.execute(
                sa_delete(expense_positions).where(
                    expense_positions.c.transaction_id == transaction_id, expense_positions.c.id.in_(removed)
                )
            )

        updates: list[dict[str, Any]] = []
        additions: list[dict[str, Any]] = []
        for ordinal, position in enumerate(positions):
            values = position.model_dump()
            values["ordinal"] = ordinal
            values["product_id"] = product_ids[position.name]
            if position.id in previous_ids:
                values["position_id"] = values.pop("id")
                updates.append(values)
            else:
                values["transaction_id"] = transaction_id
                additions.append(values)

        update = (
            sa_update(expense_positions)
            .where(
                expense_positions.c.transaction_id == transaction_id,
                expense_positions.c.id == bindparam("position_id"),
            )
            .values(
                ordinal=bindparam("ordinal"),
                product_id=bindparam("product_id"),
                name=bindparam("name"),
                quantity=bindparam("quantity"),
                unit=bindparam("unit"),
                amount=bindparam("amount"),
            )
        )
        for batch in batched(updates, _WRITE_BATCH_SIZE, strict=False):
            await self._session.execute(update, list(batch))
        for batch in batched(additions, _WRITE_BATCH_SIZE, strict=False):
            await self._session.execute(insert(expense_positions), list(batch))
