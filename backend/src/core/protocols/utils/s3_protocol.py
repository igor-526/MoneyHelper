from typing import Protocol


class S3ObjectReaderProtocol(Protocol):
    async def get_object(self, key: str) -> bytes: ...


class S3ObjectWriterProtocol(Protocol):
    async def put_object(self, key: str, data: bytes, content_type: str) -> None: ...


class S3StorageProtocol(S3ObjectReaderProtocol, S3ObjectWriterProtocol, Protocol):
    pass


class S3UrlBuilderProtocol(Protocol):
    def build_url(self, storage_key: str) -> str: ...


class S3PresignedGetUrlProtocol(Protocol):
    async def presigned_get_url(self, key: str) -> str: ...
