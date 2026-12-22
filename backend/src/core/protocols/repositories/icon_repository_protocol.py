from typing import Protocol


class IconRepositoryProtocol(Protocol):
    async def list_names(self) -> list[str]: ...


class IconLookupProtocol(Protocol):
    async def exists(self, name: str) -> bool: ...
