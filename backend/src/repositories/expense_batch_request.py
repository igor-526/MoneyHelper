from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from models import expense_batch_requests


class ExpenseBatchRequestRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def claim(self, workspace_id: UUID, key: UUID, fingerprint: str) -> tuple[str, list[UUID] | None]:
        table = expense_batch_requests
        conditions = (table.c.workspace_id == workspace_id, table.c.idempotency_key == key)
        await self._session.execute(
            insert(table)
            .values(workspace_id=workspace_id, idempotency_key=key, fingerprint=fingerprint)
            .on_conflict_do_nothing(index_elements=[table.c.workspace_id, table.c.idempotency_key])
        )
        result = await self._session.execute(
            select(table.c.fingerprint, table.c.expense_ids).where(*conditions).with_for_update()
        )
        row = result.one()
        return row.fingerprint, row.expense_ids

    async def complete(self, workspace_id: UUID, key: UUID, ids: list[UUID]) -> None:
        table = expense_batch_requests
        await self._session.execute(
            update(table)
            .where(table.c.workspace_id == workspace_id, table.c.idempotency_key == key)
            .values(expense_ids=ids)
        )
