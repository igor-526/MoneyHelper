import asyncio
from uuid import UUID

from core.entities.file import FileAttachment, StoredFile
from core.exceptions import ConflictError
from core.protocols.clock import Clock
from core.protocols.file import FileNameReader, FileUrlBuilder, FileWriter, ObjectStorage
from core.protocols.id_generator import IdGenerator
from core.services.file_validation import validate_file

MAX_NAME_ATTEMPTS = 25


class FileService:
    def __init__(
        self,
        files_reader: FileNameReader,
        files_writer: FileWriter,
        storage: ObjectStorage,
        url_builder: FileUrlBuilder,
        clock: Clock,
        ids: IdGenerator,
        *,
        key_prefix: str = "",
        max_bytes: int = 10_485_760,
    ) -> None:
        self._files_reader = files_reader
        self._files_writer = files_writer
        self._storage = storage
        self._url_builder = url_builder
        self._clock = clock
        self._ids = ids
        self._key_prefix = key_prefix.strip("/")
        self._max_bytes = max_bytes

    async def upload(self, workspace_id: UUID, *, original_filename: str | None, data: bytes) -> FileAttachment:
        validated = await asyncio.to_thread(validate_file, original_filename, data, max_bytes=self._max_bytes)

        stored_file: StoredFile | None = None
        for _ in range(MAX_NAME_ATTEMPTS):
            existing = set(
                await self._files_reader.list_stored_filenames(workspace_id, validated.stem, validated.extension)
            )
            candidate = self._next_available_name(validated.stem, validated.extension, existing)
            storage_key = self._build_storage_key(workspace_id, candidate)
            entry = StoredFile(
                id=self._ids.new(),
                workspace_id=workspace_id,
                original_filename=validated.original_filename,
                stored_filename=candidate,
                storage_key=storage_key,
                content_type=validated.content_type,
                size_bytes=validated.size_bytes,
                image_width=validated.image_width,
                image_height=validated.image_height,
                is_animated=validated.is_animated,
                created_at=self._clock.now(),
            )
            if await self._files_writer.try_create(entry):
                stored_file = entry
                break

        if stored_file is None:
            raise ConflictError("Не удалось сохранить файл из-за высокой конкуренции, повторите попытку")

        await self._storage.put_object(stored_file.storage_key, data, stored_file.content_type)
        return stored_file.to_attachment(self._url_builder.build_url(stored_file.storage_key))

    @staticmethod
    def _next_available_name(stem: str, extension: str, existing: set[str]) -> str:
        base_name = f"{stem}{extension}"
        if base_name not in existing:
            return base_name
        counter = 1
        while f"{stem}_{counter}{extension}" in existing:
            counter += 1
        return f"{stem}_{counter}{extension}"

    def _build_storage_key(self, workspace_id: UUID, stored_filename: str) -> str:
        if self._key_prefix:
            return f"{self._key_prefix}/{workspace_id}/{stored_filename}"
        return f"{workspace_id}/{stored_filename}"
