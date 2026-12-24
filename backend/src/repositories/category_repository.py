from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Row, func, insert, select
from sqlalchemy import delete as sa_delete
from sqlalchemy import update as sa_update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from core.entities import Category, CategoryType
from core.exceptions import AlreadyExistsError, ConflictError
from models import categories, transactions, workspaces

DUPLICATE_NAME_MESSAGE = "Категория с таким названием уже существует среди категорий этого типа"
DELETE_CONFLICT_MESSAGE = "Категорию нельзя удалить: есть операции"
AUTO_TOPUP_CONSTRAINT = "fk_workspace_wallets_auto_topup_category_scope"


def _map_row(row: Row[Any]) -> Category:
    return Category(
        id=row.id,
        workspace_id=row.workspace_id,
        type=row.type,
        name=row.name,
        icon=row.icon,
        parent_id=row.parent_id,
        ai_description=row.ai_description,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


class CategoryRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def lock_tree(self, workspace_id: UUID) -> None:
        # FOR NO KEY UPDATE сериализует изменения дерева и не блокирует внешние ключи воркспейса.
        await self._session.execute(
            select(workspaces.c.id).where(workspaces.c.id == workspace_id).with_for_update(key_share=True)
        )

    async def has_children(self, category_id: UUID, workspace_id: UUID) -> bool:
        children = select(categories.c.id).where(
            categories.c.workspace_id == workspace_id, categories.c.parent_id == category_id
        )
        return (await self._session.execute(select(children.exists()))).scalar_one()

    async def has_linked_expenses(self, category_id: UUID, workspace_id: UUID) -> bool:
        topups = transactions.alias("linked_topups")
        linked = (
            select(transactions.c.id)
            .select_from(transactions.join(topups, topups.c.linked_expense_id == transactions.c.id))
            .where(
                transactions.c.workspace_id == workspace_id,
                transactions.c.category_id == category_id,
                topups.c.workspace_id == workspace_id,
            )
        )
        return (await self._session.execute(select(linked.exists()))).scalar_one()

    async def add(self, category: Category) -> Category:
        try:
            await self._session.execute(
                insert(categories).values(
                    id=category.id,
                    workspace_id=category.workspace_id,
                    type=category.type,
                    name=category.name,
                    icon=category.icon,
                    parent_id=category.parent_id,
                    ai_description=category.ai_description,
                    created_at=category.created_at,
                    updated_at=category.updated_at,
                )
            )
        except IntegrityError as exc:
            raise AlreadyExistsError(DUPLICATE_NAME_MESSAGE) from exc
        return category

    async def get_by_id(self, category_id: UUID, workspace_id: UUID) -> Category | None:
        row = (
            await self._session.execute(
                select(categories).where(categories.c.id == category_id, categories.c.workspace_id == workspace_id)
            )
        ).first()
        return _map_row(row) if row is not None else None

    async def list(self, workspace_id: UUID, *, type: CategoryType | None, limit: int, offset: int) -> list[Category]:
        query = select(categories).where(categories.c.workspace_id == workspace_id)
        if type is not None:
            query = query.where(categories.c.type == type)
        rows = (
            await self._session.execute(
                query.order_by(categories.c.created_at, categories.c.id).limit(limit).offset(offset)
            )
        ).all()
        return [_map_row(row) for row in rows]

    async def count(self, workspace_id: UUID, *, type: CategoryType | None) -> int:
        query = select(func.count()).select_from(categories).where(categories.c.workspace_id == workspace_id)
        if type is not None:
            query = query.where(categories.c.type == type)
        return (await self._session.execute(query)).scalar_one()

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
        ai_description: str | None = None,
    ) -> Category | None:
        try:
            result = await self._session.execute(
                sa_update(categories)
                .where(categories.c.id == category_id, categories.c.workspace_id == workspace_id)
                .values(
                    type=type, name=name, icon=icon, updated_at=now, parent_id=parent_id, ai_description=ai_description
                )
                .returning(categories)
            )
        except IntegrityError as exc:
            constraint = getattr(exc.orig and exc.orig.__cause__, "constraint_name", None)
            if constraint == AUTO_TOPUP_CONSTRAINT:
                raise ConflictError("Нельзя изменить тип категории автопополнения") from exc
            if constraint == "fk_categories_parent":
                raise ConflictError("Нельзя изменить тип категории с дочерними категориями") from exc
            raise AlreadyExistsError(DUPLICATE_NAME_MESSAGE) from exc
        row = result.first()
        return _map_row(row) if row is not None else None

    async def delete(self, category_id: UUID, workspace_id: UUID) -> bool:
        try:
            result = await self._session.execute(
                sa_delete(categories)
                .where(categories.c.id == category_id, categories.c.workspace_id == workspace_id)
                .returning(categories.c.id)
            )
        except IntegrityError as exc:
            constraint = getattr(exc.orig and exc.orig.__cause__, "constraint_name", None)
            if constraint == AUTO_TOPUP_CONSTRAINT:
                raise ConflictError("Нельзя удалить категорию автопополнения") from exc
            if constraint == "fk_categories_parent":
                raise ConflictError("Нельзя удалить категорию с дочерними категориями") from exc
            raise ConflictError(DELETE_CONFLICT_MESSAGE) from exc
        return result.first() is not None
