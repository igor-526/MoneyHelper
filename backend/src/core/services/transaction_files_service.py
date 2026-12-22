from collections.abc import Sequence
from uuid import UUID

from core.entities import FileAttachment, StoredFile, Transaction
from core.exceptions import NotFoundError
from core.protocols.repositories import FileLookupProtocol, TransactionFileRepositoryProtocol
from core.protocols.utils import S3UrlBuilderProtocol

FILE_NOT_FOUND_MESSAGE = "Файл не найден"


def _to_attachments(files: Sequence[StoredFile], url_builder: S3UrlBuilderProtocol) -> tuple[FileAttachment, ...]:
    return tuple(stored.to_attachment(url_builder.build_url(stored.storage_key)) for stored in files)


class TransactionFilesService:
    def __init__(
        self,
        file_reader: FileLookupProtocol | None,
        transaction_files: TransactionFileRepositoryProtocol | None,
        url_builder: S3UrlBuilderProtocol | None,
    ) -> None:
        self._file_reader = file_reader
        self._transaction_files = transaction_files
        self._url_builder = url_builder

    async def validate(self, workspace_id: UUID, file_ids: Sequence[UUID]) -> list[StoredFile]:
        if not file_ids:
            return []
        if self._file_reader is None:
            raise NotFoundError(FILE_NOT_FOUND_MESSAGE)
        unique_ids = list(dict.fromkeys(file_ids))
        found = await self._file_reader.get_by_ids(workspace_id, unique_ids)
        by_id = {stored.id: stored for stored in found}
        if len(by_id) != len(unique_ids):
            raise NotFoundError(FILE_NOT_FOUND_MESSAGE)
        return [by_id[file_id] for file_id in unique_ids]

    async def replace(self, transaction_id: UUID, files: Sequence[StoredFile]) -> None:
        if self._transaction_files is not None:
            await self._transaction_files.replace_for_transaction(transaction_id, [stored.id for stored in files])

    def with_direct_files(self, transaction: Transaction, files: Sequence[StoredFile]) -> Transaction:
        if not files or self._url_builder is None:
            return transaction.model_copy(update={"files": ()})
        return transaction.model_copy(update={"files": _to_attachments(files, self._url_builder)})

    async def with_files(self, transactions: list[Transaction]) -> list[Transaction]:
        if not transactions or self._transaction_files is None or self._url_builder is None:
            return transactions
        by_transaction = await self._transaction_files.list_by_transaction_ids([item.id for item in transactions])
        return [
            item.model_copy(update={"files": _to_attachments(by_transaction.get(item.id, ()), self._url_builder)})
            for item in transactions
        ]
