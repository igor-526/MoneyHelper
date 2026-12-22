from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import delete, insert, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from core.entities import StoredFile
from models import files, transaction_files

from .file_repository import row_to_stored_file


class TransactionFileRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def replace_for_transaction(self, transaction_id: UUID, file_ids: Sequence[UUID]) -> None:
        await self._session.execute(
            delete(transaction_files).where(transaction_files.c.transaction_id == transaction_id)
        )
        if not file_ids:
            return
        rows = [
            {"transaction_id": transaction_id, "file_id": file_id, "position": index}
            for index, file_id in enumerate(file_ids)
        ]
        await self._session.execute(insert(transaction_files), rows)

    async def attach_to_transactions(self, transaction_ids: Sequence[UUID], file_ids: Sequence[UUID]) -> None:
        if not transaction_ids or not file_ids:
            return
        rows = [
            {"transaction_id": transaction_id, "file_id": file_id, "position": index}
            for transaction_id in transaction_ids
            for index, file_id in enumerate(file_ids)
        ]
        statement = (
            pg_insert(transaction_files)
            .values(rows)
            .on_conflict_do_nothing(index_elements=[transaction_files.c.transaction_id, transaction_files.c.file_id])
        )
        await self._session.execute(statement)

    async def list_by_transaction_ids(self, transaction_ids: Sequence[UUID]) -> dict[UUID, list[StoredFile]]:
        if not transaction_ids:
            return {}
        statement = (
            select(transaction_files.c.transaction_id.label("tx_id"), files)
            .select_from(transaction_files.join(files, transaction_files.c.file_id == files.c.id))
            .where(transaction_files.c.transaction_id.in_(list(transaction_ids)))
            .order_by(transaction_files.c.transaction_id, transaction_files.c.position)
        )
        rows = (await self._session.execute(statement)).mappings().all()
        grouped: dict[UUID, list[StoredFile]] = {}
        for row in rows:
            tx_id = UUID(str(row["tx_id"]))
            grouped.setdefault(tx_id, []).append(row_to_stored_file(row))
        return grouped
