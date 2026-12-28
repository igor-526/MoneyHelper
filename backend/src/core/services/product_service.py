from uuid import UUID

from core.entities import ProductGroup, ProductStats
from core.exceptions import NotFoundError
from core.protocols.repositories import ProductRepositoryProtocol

NOT_FOUND_MESSAGE = "Товар не найден"


class ProductService:
    def __init__(self, products: ProductRepositoryProtocol) -> None:
        self._products = products

    async def list_products(
        self,
        workspace_id: UUID,
        *,
        search: str | None,
        ungrouped: bool,
        group_id: UUID | None,
        limit: int,
        offset: int,
    ) -> tuple[list[ProductStats], int]:
        return await self._products.list_products(
            workspace_id, search=search, ungrouped=ungrouped, group_id=group_id, limit=limit, offset=offset
        )

    async def get_product(self, product_id: UUID, workspace_id: UUID) -> tuple[ProductStats, list[ProductGroup]]:
        product = await self._products.get_stats(product_id, workspace_id)
        if product is None:
            raise NotFoundError(NOT_FOUND_MESSAGE)
        return product, await self._products.list_groups(product_id, workspace_id)
