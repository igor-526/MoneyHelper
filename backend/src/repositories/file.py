from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import RowMapping, delete, insert, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from core.entities.file import StoredFile
from models.file import files, transaction_files


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _row_to_stored_file(row: RowMapping) -> StoredFile:
    return StoredFile(
        id=row["id"],
        workspace_id=row["workspace_id"],
        original_filename=row["original_filename"],
        stored_filename=row["stored_filename"],
        storage_key=row["storage_key"],
        content_type=row["content_type"],
        size_bytes=row["size_bytes"],
        image_width=row["image_width"],
        image_height=row["image_height"],
        is_animated=row["is_animated"],
        created_at=row["created_at"],
    )


class FileRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def try_create(self, file: StoredFile) -> bool:
        statement = (
            pg_insert(files)
            .values(
                id=file.id,
                workspace_id=file.workspace_id,
                original_filename=file.original_filename,
                stored_filename=file.stored_filename,
                storage_key=file.storage_key,
                content_type=file.content_type,
                size_bytes=file.size_bytes,
                image_width=file.image_width,
                image_height=file.image_height,
                is_animated=file.is_animated,
                created_at=file.created_at,
            )
            .on_conflict_do_nothing()
            .returning(files.c.id)
        )
        return (await self._session.scalar(statement)) is not None

    async def list_stored_filenames(self, workspace_id: UUID, stem: str, extension: str) -> list[str]:
        base_name = f"{stem}{extension}"
        pattern = f"{_escape_like(stem)}\\_%{_escape_like(extension)}"
        statement = select(files.c.stored_filename).where(
            files.c.workspace_id == workspace_id,
            or_(
                files.c.stored_filename == base_name,
                files.c.stored_filename.like(pattern, escape="\\"),
            ),
        )
        return list((await self._session.scalars(statement)).all())

    async def get_by_ids(self, workspace_id: UUID, file_ids: Sequence[UUID]) -> list[StoredFile]:
        if not file_ids:
            return []
        statement = select(files).where(
            files.c.workspace_id == workspace_id,
            files.c.id.in_(list(file_ids)),
        )
        rows = (await self._session.execute(statement)).mappings().all()
        return [_row_to_stored_file(row) for row in rows]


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
            grouped.setdefault(tx_id, []).append(_row_to_stored_file(row))
        return grouped
