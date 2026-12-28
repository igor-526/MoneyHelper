from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from core.entities import ProductGroup, ProductGroupStats, ProductStats
from core.exceptions import ConflictError, NotFoundError
from core.protocols.repositories import ProductGroupRepositoryProtocol, ProductListReaderProtocol

NOT_FOUND_MESSAGE = "Группа не найдена"
PRODUCT_NOT_FOUND_MESSAGE = "Товар не найден"
LIST_LIMIT = 10_000


class ProductGroupService:
    def __init__(self, groups: ProductGroupRepositoryProtocol, products: ProductListReaderProtocol) -> None:
        self._groups = groups
        self._products = products

    async def create_group(self, workspace_id: UUID, *, name: str, parent_ids: Sequence[UUID]) -> ProductGroupStats:
        unique_parents = list(dict.fromkeys(parent_ids))
        await self._groups.lock_workspace(workspace_id)
        await self._ensure_groups_exist(workspace_id, unique_parents)
        group = await self._groups.add(
            ProductGroup(workspace_id=workspace_id, name=name, created_at=datetime.now(UTC))
        )
        if unique_parents:
            await self._groups.add_links(unique_parents, [], [group.id])
        return await self.get_group(group.id, workspace_id)

    async def get_group(self, group_id: UUID, workspace_id: UUID) -> ProductGroupStats:
        group = await self._groups.get_stats(group_id, workspace_id)
        if group is None:
            raise NotFoundError(NOT_FOUND_MESSAGE)
        return group

    async def get_group_detail(
        self, group_id: UUID, workspace_id: UUID
    ) -> tuple[ProductGroupStats, list[ProductGroup], list[ProductGroupStats], list[ProductStats]]:
        group = await self.get_group(group_id, workspace_id)
        parents = await self._groups.list_parents(group_id, workspace_id)
        subgroups, _ = await self._groups.list_groups(
            workspace_id, search=None, root=False, parent_id=group_id, limit=None, offset=0
        )
        group_products, _ = await self._products.list_products(
            workspace_id, search=None, ungrouped=False, group_id=group_id, limit=None, offset=0
        )
        return group, parents, subgroups, group_products

    async def list_groups(
        self, workspace_id: UUID, *, search: str | None, root: bool, parent_id: UUID | None, limit: int, offset: int
    ) -> tuple[list[ProductGroupStats], int]:
        return await self._groups.list_groups(
            workspace_id, search=search, root=root, parent_id=parent_id, limit=limit, offset=offset
        )

    async def rename_group(self, group_id: UUID, workspace_id: UUID, name: str) -> ProductGroupStats:
        renamed = await self._groups.rename(group_id, workspace_id, name)
        if renamed is None:
            raise NotFoundError(NOT_FOUND_MESSAGE)
        return await self.get_group(group_id, workspace_id)

    async def delete_group(self, group_id: UUID, workspace_id: UUID) -> None:
        await self._groups.lock_workspace(workspace_id)
        if not await self._groups.delete(group_id, workspace_id):
            raise NotFoundError(NOT_FOUND_MESSAGE)

    async def forbidden_parents(self, group_id: UUID, workspace_id: UUID) -> list[UUID]:
        await self.get_group(group_id, workspace_id)
        descendants = await self._groups.list_descendant_ids([group_id])
        return [group_id, *sorted(descendants - {group_id})]

    async def add_links(
        self,
        workspace_id: UUID,
        *,
        parent_ids: Sequence[UUID],
        product_ids: Sequence[UUID],
        group_ids: Sequence[UUID],
    ) -> None:
        parents = list(dict.fromkeys(parent_ids))
        products = list(dict.fromkeys(product_ids))
        groups = list(dict.fromkeys(group_ids))
        await self._groups.lock_workspace(workspace_id)
        await self._ensure_groups_exist(workspace_id, parents)
        await self._ensure_groups_exist(workspace_id, groups)
        await self._ensure_products_exist(workspace_id, products)
        cycle_name = await self._groups.find_cycle_name(parents, groups)
        if cycle_name is not None:
            raise ConflictError(f"Нельзя добавить группу «{cycle_name}» саму в себя")
        await self._groups.add_links(parents, products, groups)

    async def remove_links(
        self, workspace_id: UUID, *, parent_id: UUID, product_ids: Sequence[UUID], group_ids: Sequence[UUID]
    ) -> None:
        await self._groups.lock_workspace(workspace_id)
        await self._ensure_groups_exist(workspace_id, [parent_id])
        await self._groups.remove_links(parent_id, list(product_ids), list(group_ids))

    async def _ensure_groups_exist(self, workspace_id: UUID, group_ids: Sequence[UUID]) -> dict[UUID, str]:
        if not group_ids:
            return {}
        found = {group.id: group.name for group in await self._groups.list_by_ids(workspace_id, group_ids)}
        if set(group_ids) - found.keys():
            raise NotFoundError(NOT_FOUND_MESSAGE)
        return found

    async def _ensure_products_exist(self, workspace_id: UUID, product_ids: Sequence[UUID]) -> None:
        if not product_ids:
            return
        found = await self._groups.list_product_ids(workspace_id, product_ids)
        if set(product_ids) - found:
            raise NotFoundError(PRODUCT_NOT_FOUND_MESSAGE)
