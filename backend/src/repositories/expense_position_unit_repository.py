from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from core.entities import ExpensePositionUnitEntry
from models import expense_position_units


class ExpensePositionUnitRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_units(self) -> list[ExpensePositionUnitEntry]:
        rows = await self._session.execute(
            select(expense_position_units).order_by(expense_position_units.c.code.collate("C"))
        )
        return [ExpensePositionUnitEntry.model_validate(row) for row in rows.mappings()]

    async def upsert_many(self, entries: Sequence[ExpensePositionUnitEntry]) -> None:
        if entries:
            statement = insert(expense_position_units).values([entry.model_dump() for entry in entries])
            await self._session.execute(
                statement.on_conflict_do_update(
                    index_elements=[expense_position_units.c.id],
                    set_={
                        column: statement.excluded[column]
                        for column in ("code", "label", "aliases", "base_code", "factor")
                    },
                )
            )
