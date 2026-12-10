from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from core.exceptions import StorageUnavailableError
from core.protocols.clock import Clock
from core.protocols.file import (
    FileLookup,
    FileNameReader,
    FileUrlBuilder,
    FileWriter,
    ObjectStorage,
    TransactionFileRepository,
)
from core.protocols.id_generator import IdGenerator
from core.services.file import FileService
from depends.providers import get_clock, get_id_generator
from repositories.file import FileRepository as SqlFileRepository
from repositories.file import TransactionFileRepository as SqlTransactionFileRepository
from settings import settings
from utils.database import get_session
from utils.s3_storage import PublicFileUrlBuilder, S3ObjectStorage, S3Options


def get_file_repository(session: Annotated[AsyncSession, Depends(get_session)]) -> SqlFileRepository:
    return SqlFileRepository(session)


def get_file_reader(repo: Annotated[SqlFileRepository, Depends(get_file_repository)]) -> FileLookup:
    return repo


def get_file_name_reader(repo: Annotated[SqlFileRepository, Depends(get_file_repository)]) -> FileNameReader:
    return repo


def get_file_writer(repo: Annotated[SqlFileRepository, Depends(get_file_repository)]) -> FileWriter:
    return repo


def get_transaction_file_repository(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> TransactionFileRepository:
    return SqlTransactionFileRepository(session)


def get_file_url_builder() -> FileUrlBuilder:
    return PublicFileUrlBuilder(settings.s3_public_base_url)


def get_file_max_bytes() -> int:
    return settings.file_max_bytes


def get_object_storage() -> ObjectStorage:
    if not settings.s3_configured:
        raise StorageUnavailableError("Файловое хранилище не настроено")
    return S3ObjectStorage(
        S3Options(
            endpoint_url=settings.s3_endpoint_url,
            region=settings.s3_region,
            bucket=settings.s3_bucket,
            access_key_id=settings.s3_access_key_id.get_secret_value().strip(),
            secret_access_key=settings.s3_secret_access_key.get_secret_value().strip(),
            addressing_style=settings.s3_addressing_style,
        )
    )


def get_file_service(
    files_reader: Annotated[FileNameReader, Depends(get_file_name_reader)],
    files_writer: Annotated[FileWriter, Depends(get_file_writer)],
    storage: Annotated[ObjectStorage, Depends(get_object_storage)],
    url_builder: Annotated[FileUrlBuilder, Depends(get_file_url_builder)],
    clock: Annotated[Clock, Depends(get_clock)],
    ids: Annotated[IdGenerator, Depends(get_id_generator)],
    max_bytes: Annotated[int, Depends(get_file_max_bytes)],
) -> FileService:
    return FileService(
        files_reader=files_reader,
        files_writer=files_writer,
        storage=storage,
        url_builder=url_builder,
        clock=clock,
        ids=ids,
        key_prefix=settings.s3_key_prefix,
        max_bytes=max_bytes,
    )
