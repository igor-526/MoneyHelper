from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from core.entities import ProductGroup, ProductGroupStats


class ProductGroupRepositoryProtocol(Protocol):
    async def lock_workspace(self, workspace_id: UUID) -> None: ...

    async def add(self, group: ProductGroup) -> ProductGroup: ...

    async def get_stats(self, group_id: UUID, workspace_id: UUID) -> ProductGroupStats | None: ...

    async def list_groups(
        self,
        workspace_id: UUID,
        *,
        search: str | None,
        root: bool,
        parent_id: UUID | None,
        limit: int | None,
        offset: int,
    ) -> tuple[list[ProductGroupStats], int]: ...

    async def list_parents(self, group_id: UUID, workspace_id: UUID) -> list[ProductGroup]: ...

    async def list_by_ids(self, workspace_id: UUID, group_ids: Sequence[UUID]) -> list[ProductGroup]: ...

    async def list_product_ids(self, workspace_id: UUID, product_ids: Sequence[UUID]) -> set[UUID]: ...

    async def rename(self, group_id: UUID, workspace_id: UUID, name: str) -> ProductGroup | None: ...

    async def delete(self, group_id: UUID, workspace_id: UUID) -> bool: ...

    async def find_cycle_name(self, parent_ids: Sequence[UUID], group_ids: Sequence[UUID]) -> str | None: ...

    async def list_descendant_ids(self, group_ids: Sequence[UUID]) -> set[UUID]: ...

    async def add_links(
        self, parent_ids: Sequence[UUID], product_ids: Sequence[UUID], group_ids: Sequence[UUID]
    ) -> None: ...

    async def remove_links(self, parent_id: UUID, product_ids: Sequence[UUID], group_ids: Sequence[UUID]) -> None: ...
