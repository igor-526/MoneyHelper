from datetime import UTC, datetime
from uuid import UUID

from core.entities import Category, CategoryType
from core.exceptions import ClientError, ConflictError, NotFoundError
from core.protocols.repositories import CategoryRepositoryProtocol, IconLookupProtocol

from .icon_service import UNKNOWN_ICON_MESSAGE

NOT_FOUND_MESSAGE = "Категория не найдена"
PARENT_NOT_FOUND_MESSAGE = "Родительская категория не найдена"
CYCLE_MESSAGE = "В качестве родителя нельзя выбрать саму категорию или её потомка"


class CategoryService:
    def __init__(self, categories: CategoryRepositoryProtocol, icons: IconLookupProtocol) -> None:
        self._categories = categories
        self._icons = icons

    async def create_category(
        self,
        workspace_id: UUID,
        *,
        type: CategoryType,
        name: str,
        icon: str,
        parent_id: UUID | None = None,
        ai_description: str | None = None,
    ) -> Category:
        await self._ensure_icon_exists(icon)
        await self._categories.lock_tree(workspace_id)
        await self._get_parent(workspace_id, type, parent_id)
        category = Category(
            workspace_id=workspace_id,
            type=type,
            name=name,
            icon=icon,
            parent_id=parent_id,
            ai_description=ai_description,
        )
        return await self._categories.add(category)

    async def get_category(self, category_id: UUID, workspace_id: UUID) -> Category:
        category = await self._categories.get_by_id(category_id, workspace_id)
        if category is None:
            raise NotFoundError(NOT_FOUND_MESSAGE)
        return category

    async def list_categories(
        self, workspace_id: UUID, *, type: CategoryType | None, limit: int, offset: int
    ) -> tuple[list[Category], int]:
        items = await self._categories.list(workspace_id, type=type, limit=limit, offset=offset)
        total = await self._categories.count(workspace_id, type=type)
        return items, total

    async def update_category(
        self,
        category_id: UUID,
        workspace_id: UUID,
        *,
        type: CategoryType,
        name: str,
        icon: str,
        parent_id: UUID | None = None,
        ai_description: str | None = None,
    ) -> Category:
        await self._ensure_icon_exists(icon)
        await self._categories.lock_tree(workspace_id)
        current = await self.get_category(category_id, workspace_id)
        if current.type != type:
            if await self._categories.has_children(category_id, workspace_id):
                raise ConflictError("Нельзя изменить тип категории с дочерними категориями")
            if await self._categories.has_linked_expenses(category_id, workspace_id):
                raise ConflictError("Нельзя изменить тип категории расходов со связанными автопополнениями")
        if parent_id == category_id:
            raise ClientError(CYCLE_MESSAGE)
        parent = await self._get_parent(workspace_id, type, parent_id)
        visited = {category_id}
        while parent is not None:
            if parent.id in visited:
                raise ClientError(CYCLE_MESSAGE)
            visited.add(parent.id)
            if parent.parent_id is None:
                break
            parent = await self._categories.get_by_id(parent.parent_id, workspace_id)
        category = await self._categories.update(
            category_id,
            workspace_id,
            type=type,
            name=name,
            icon=icon,
            now=datetime.now(UTC),
            parent_id=parent_id,
            ai_description=ai_description,
        )
        if category is None:
            raise NotFoundError(NOT_FOUND_MESSAGE)
        return category

    async def delete_category(self, category_id: UUID, workspace_id: UUID) -> None:
        await self._categories.lock_tree(workspace_id)
        if await self._categories.has_children(category_id, workspace_id):
            raise ConflictError("Нельзя удалить категорию с дочерними категориями")
        deleted = await self._categories.delete(category_id, workspace_id)
        if not deleted:
            raise NotFoundError(NOT_FOUND_MESSAGE)

    async def _ensure_icon_exists(self, icon: str) -> None:
        if not await self._icons.exists(icon):
            raise ClientError(UNKNOWN_ICON_MESSAGE)

    async def _get_parent(
        self, workspace_id: UUID, category_type: CategoryType, parent_id: UUID | None
    ) -> Category | None:
        if parent_id is None:
            return None
        parent = await self._categories.get_by_id(parent_id, workspace_id)
        if parent is None:
            raise NotFoundError(PARENT_NOT_FOUND_MESSAGE)
        if parent.type != category_type:
            raise ClientError("Тип родительской категории должен совпадать с типом дочерней")
        return parent
