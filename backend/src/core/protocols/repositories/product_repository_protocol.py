from typing import Protocol
from uuid import UUID

from core.entities import ProductGroup, ProductStats


class ProductListReaderProtocol(Protocol):
    async def list_products(
        self,
        workspace_id: UUID,
        *,
        search: str | None,
        ungrouped: bool,
        group_id: UUID | None,
        limit: int | None,
        offset: int,
    ) -> tuple[list[ProductStats], int]: ...


class ProductRepositoryProtocol(ProductListReaderProtocol, Protocol):
    async def get_stats(self, product_id: UUID, workspace_id: UUID) -> ProductStats | None: ...

    async def list_groups(self, product_id: UUID, workspace_id: UUID) -> list[ProductGroup]: ...
