from collections.abc import Sequence
from uuid import UUID

from core.entities.file import FileAttachment, StoredFile
from core.entities.transaction import Transaction
from core.exceptions import NotFoundError
from core.protocols.file import FileLookup, FileUrlBuilder, TransactionFileReader

FILE_NOT_FOUND_MESSAGE = "Файл не найден"


def normalize_file_ids(file_ids: Sequence[UUID]) -> list[UUID]:
    return list(dict.fromkeys(file_ids))


async def validate_workspace_files(
    reader: FileLookup, workspace_id: UUID, file_ids: Sequence[UUID]
) -> list[StoredFile]:
    unique_ids = normalize_file_ids(file_ids)
    if not unique_ids:
        return []
    found = await reader.get_by_ids(workspace_id, unique_ids)
    by_id = {stored.id: stored for stored in found}
    if len(by_id) != len(unique_ids):
        raise NotFoundError(FILE_NOT_FOUND_MESSAGE)
    return [by_id[file_id] for file_id in unique_ids]


def to_attachments(files: Sequence[StoredFile], url_builder: FileUrlBuilder) -> tuple[FileAttachment, ...]:
    return tuple(stored.to_attachment(url_builder.build_url(stored.storage_key)) for stored in files)


async def attach_files_to_transactions(
    repo: TransactionFileReader,
    url_builder: FileUrlBuilder,
    items: list[Transaction],
) -> list[Transaction]:
    if not items:
        return items
    by_tx = await repo.list_by_transaction_ids([item.id for item in items])
    return [item.model_copy(update={"files": to_attachments(by_tx.get(item.id, ()), url_builder)}) for item in items]
