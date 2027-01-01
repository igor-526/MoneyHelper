import asyncio
import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal
from urllib.parse import quote

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError
from botocore.exceptions import ClientError as BotoClientError

from core.exceptions import StorageOperationError
from settings import AI_EXPENSE_PRESIGNED_URL_TTL_SECONDS

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class S3Options:
    endpoint_url: str
    region: str
    bucket: str
    access_key_id: str
    secret_access_key: str
    addressing_style: Literal["path", "virtual", "auto"] = "path"
    connect_timeout: int = 5
    read_timeout: int = 30


class S3Storage:
    def __init__(self, options: S3Options) -> None:
        self._bucket = options.bucket
        self._client: S3Client = boto3.client(
            "s3",
            endpoint_url=options.endpoint_url,
            region_name=options.region,
            aws_access_key_id=options.access_key_id,
            aws_secret_access_key=options.secret_access_key,
            config=Config(
                s3={"addressing_style": options.addressing_style},
                connect_timeout=options.connect_timeout,
                read_timeout=options.read_timeout,
                retries={"max_attempts": 2, "mode": "standard"},
            ),
        )

    async def put_object(self, key: str, data: bytes, content_type: str) -> None:
        try:
            await asyncio.to_thread(self._put_sync, key, data, content_type)
        except (BotoClientError, BotoCoreError, OSError) as exc:
            self._log_error("put_object", exc)
            raise StorageOperationError("Не удалось обратиться к файловому хранилищу") from None

    async def get_object(self, key: str) -> bytes:
        try:
            return await asyncio.to_thread(self._get_sync, key)
        except (BotoClientError, BotoCoreError, OSError) as exc:
            self._log_error("get_object", exc)
            raise StorageOperationError("Не удалось обратиться к файловому хранилищу") from None

    async def presigned_get_url(self, key: str) -> str:
        try:
            return await asyncio.to_thread(self._presign_get_sync, key)
        except (BotoClientError, BotoCoreError, OSError) as exc:
            self._log_error("presigned_get_url", exc)
            raise StorageOperationError("Не удалось обратиться к файловому хранилищу") from None

    def _put_sync(self, key: str, data: bytes, content_type: str) -> None:
        self._client.put_object(
            Bucket=self._bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
        )

    def _get_sync(self, key: str) -> bytes:
        response = self._client.get_object(Bucket=self._bucket, Key=key)
        body = response["Body"]
        try:
            return bytes(body.read())
        finally:
            body.close()

    def _presign_get_sync(self, key: str) -> str:
        return self._client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self._bucket, "Key": key},
            ExpiresIn=AI_EXPENSE_PRESIGNED_URL_TTL_SECONDS,
        )

    @staticmethod
    def _log_error(operation: str, exc: Exception) -> None:
        code = ""
        if isinstance(exc, BotoClientError):
            code = str(exc.response.get("Error", {}).get("Code", ""))
        logger.warning("Ошибка S3 (%s): %s %s", operation, type(exc).__name__, code)


class S3UrlBuilder:
    def __init__(self, public_base_url: str) -> None:
        self._public_base_url = public_base_url.rstrip("/")

    def build_url(self, storage_key: str) -> str:
        encoded_key = quote(storage_key.lstrip("/"), safe="/")
        if not self._public_base_url:
            return f"/{encoded_key}"
        return f"{self._public_base_url}/{encoded_key}"
