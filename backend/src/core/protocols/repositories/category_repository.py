from datetime import datetime
from typing import Protocol
from uuid import UUID

from core.entities import Category, CategoryType


class CategoryRepository(Protocol):
    async def lock_tree(self, workspace_id: UUID) -> None: ...

    async def has_children(self, category_id: UUID, workspace_id: UUID) -> bool: ...

    async def has_linked_expenses(self, category_id: UUID, workspace_id: UUID) -> bool: ...

    async def add(self, category: Category) -> Category: ...

    async def get_by_id(self, category_id: UUID, workspace_id: UUID) -> Category | None: ...

    async def list(
        self, workspace_id: UUID, *, type: CategoryType | None, limit: int, offset: int
    ) -> list[Category]: ...

    async def count(self, workspace_id: UUID, *, type: CategoryType | None) -> int: ...

    async def update(
        self,
        category_id: UUID,
        workspace_id: UUID,
        *,
        type: CategoryType,
        name: str,
        icon: str,
        now: datetime,
        parent_id: UUID | None = None,
    ) -> Category | None: ...

    async def delete(self, category_id: UUID, workspace_id: UUID) -> bool: ...
