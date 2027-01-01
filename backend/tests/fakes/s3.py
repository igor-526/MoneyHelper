from urllib.parse import quote

from core.exceptions import StorageOperationError


class InMemoryS3Storage:
    def __init__(self, *, fail_put: bool = False, fail_get: bool = False) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}
        self.put_calls: list[tuple[str, bytes, str]] = []
        self.get_calls: list[str] = []
        self.presign_calls: list[str] = []
        self._presign_seq = 0
        self.fail_put = fail_put
        self.fail_get = fail_get

    async def put_object(self, key: str, data: bytes, content_type: str) -> None:
        if self.fail_put:
            raise StorageOperationError("Не удалось обратиться к файловому хранилищу")
        self.put_calls.append((key, data, content_type))
        self.objects[key] = (data, content_type)

    async def get_object(self, key: str) -> bytes:
        if self.fail_get or key not in self.objects:
            raise StorageOperationError("Не удалось обратиться к файловому хранилищу")
        self.get_calls.append(key)
        return self.objects[key][0]

    async def presigned_get_url(self, key: str) -> str:
        self.presign_calls.append(key)
        self._presign_seq += 1
        return (
            f"https://s3.example/{quote(key.lstrip('/'), safe='/')}"
            f"?X-Amz-Expires=300&X-Amz-Signature=sig{self._presign_seq}"
        )


class FakeS3UrlBuilder:
    def __init__(self, base_url: str = "http://localhost:9000/moneyhelper") -> None:
        self._base_url = base_url.rstrip("/")

    def build_url(self, storage_key: str) -> str:
        encoded = quote(storage_key.lstrip("/"), safe="/")
        if not self._base_url:
            return f"/{encoded}"
        return f"{self._base_url}/{encoded}"


class FakeS3PresignedGetUrl:
    def __init__(self, base_url: str = "https://s3.example") -> None:
        self._base_url = base_url.rstrip("/")
        self.calls: list[str] = []
        self._seq = 0

    async def presigned_get_url(self, key: str) -> str:
        self.calls.append(key)
        self._seq += 1
        encoded = quote(key.lstrip("/"), safe="/")
        return f"{self._base_url}/{encoded}?X-Amz-Expires=300&X-Amz-Signature=sig{self._seq}"
