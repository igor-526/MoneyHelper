from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, Row, exists, func, select, text
from sqlalchemy import delete as sa_delete
from sqlalchemy import update as sa_update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from core.entities import ProductGroup, ProductGroupStats
from core.exceptions import AlreadyExistsError
from models import product_group_groups, product_group_products, product_groups, products

DUPLICATE_NAME_MESSAGE = "Группа с таким названием уже существует"


def _stats_query() -> Any:
    product_count = (
        select(func.count())
        .where(product_group_products.c.group_id == product_groups.c.id)
        .correlate(product_groups)
        .scalar_subquery()
    )
    group_count = (
        select(func.count())
        .where(product_group_groups.c.parent_id == product_groups.c.id)
        .correlate(product_groups)
        .scalar_subquery()
    )
    parent_count = (
        select(func.count())
        .where(product_group_groups.c.child_id == product_groups.c.id)
        .correlate(product_groups)
        .scalar_subquery()
    )
    return select(
        product_groups,
        product_count.label("product_count"),
        group_count.label("group_count"),
        parent_count.label("parent_count"),
    )


def _map_stats(row: Row[Any]) -> ProductGroupStats:
    return ProductGroupStats(
        id=row.id,
        workspace_id=row.workspace_id,
        name=row.name,
        created_at=row.created_at,
        product_count=row.product_count,
        group_count=row.group_count,
        parent_count=row.parent_count,
    )


def _map_group(row: Row[Any]) -> ProductGroup:
    return ProductGroup(id=row.id, workspace_id=row.workspace_id, name=row.name, created_at=row.created_at)


class ProductGroupRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def lock_workspace(self, workspace_id: UUID) -> None:
        await self._session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
            {"key": f"product-groups:{workspace_id}"},
        )

    async def add(self, group: ProductGroup) -> ProductGroup:
        try:
            await self._session.execute(pg_insert(product_groups).values(**group.model_dump()))
        except IntegrityError as exc:
            raise AlreadyExistsError(DUPLICATE_NAME_MESSAGE) from exc
        return group

    async def get_stats(self, group_id: UUID, workspace_id: UUID) -> ProductGroupStats | None:
        query = _stats_query().where(product_groups.c.id == group_id, product_groups.c.workspace_id == workspace_id)
        row = (await self._session.execute(query)).first()
        return _map_stats(row) if row is not None else None

    async def list_groups(
        self,
        workspace_id: UUID,
        *,
        search: str | None,
        root: bool,
        parent_id: UUID | None,
        limit: int | None,
        offset: int,
    ) -> tuple[list[ProductGroupStats], int]:
        conditions: list[ColumnElement[bool]] = [product_groups.c.workspace_id == workspace_id]
        if search:
            conditions.append(product_groups.c.name.icontains(search, autoescape=True))
        if root:
            conditions.append(~exists().where(product_group_groups.c.child_id == product_groups.c.id))
        if parent_id is not None:
            conditions.append(
                exists().where(
                    product_group_groups.c.child_id == product_groups.c.id,
                    product_group_groups.c.parent_id == parent_id,
                )
            )
        total = (
            await self._session.execute(select(func.count()).select_from(product_groups).where(*conditions))
        ).scalar_one()
        query = _stats_query().where(*conditions).order_by(product_groups.c.created_at, product_groups.c.id)
        query = query.offset(offset)
        if limit is not None:
            query = query.limit(limit)
        rows = (await self._session.execute(query)).all()
        return [_map_stats(row) for row in rows], total

    async def list_parents(self, group_id: UUID, workspace_id: UUID) -> list[ProductGroup]:
        query = (
            select(product_groups)
            .join(product_group_groups, product_group_groups.c.parent_id == product_groups.c.id)
            .where(product_group_groups.c.child_id == group_id, product_groups.c.workspace_id == workspace_id)
            .order_by(product_groups.c.created_at, product_groups.c.id)
        )
        return [_map_group(row) for row in (await self._session.execute(query)).all()]

    async def list_by_ids(self, workspace_id: UUID, group_ids: Sequence[UUID]) -> list[ProductGroup]:
        query = select(product_groups).where(
            product_groups.c.workspace_id == workspace_id, product_groups.c.id.in_(group_ids)
        )
        return [_map_group(row) for row in (await self._session.execute(query)).all()]

    async def list_product_ids(self, workspace_id: UUID, product_ids: Sequence[UUID]) -> set[UUID]:
        query = select(products.c.id).where(products.c.workspace_id == workspace_id, products.c.id.in_(product_ids))
        return set((await self._session.execute(query)).scalars())

    async def rename(self, group_id: UUID, workspace_id: UUID, name: str) -> ProductGroup | None:
        try:
            result = await self._session.execute(
                sa_update(product_groups)
                .where(product_groups.c.id == group_id, product_groups.c.workspace_id == workspace_id)
                .values(name=name)
                .returning(product_groups)
            )
        except IntegrityError as exc:
            raise AlreadyExistsError(DUPLICATE_NAME_MESSAGE) from exc
        row = result.first()
        return _map_group(row) if row is not None else None

    async def delete(self, group_id: UUID, workspace_id: UUID) -> bool:
        result = await self._session.execute(
            sa_delete(product_groups).where(
                product_groups.c.id == group_id, product_groups.c.workspace_id == workspace_id
            )
        )
        return bool(result.rowcount)  # type: ignore[attr-defined]

    async def find_cycle_name(self, parent_ids: Sequence[UUID], group_ids: Sequence[UUID]) -> str | None:
        if not parent_ids or not group_ids:
            return None
        reach = (
            select(
                product_groups.c.id.label("origin_id"),
                product_groups.c.id.label("node_id"),
                product_groups.c.name.label("origin_name"),
            )
            .where(product_groups.c.id.in_(group_ids))
            .cte("group_reach", recursive=True)
        )
        reach = reach.union_all(
            select(
                reach.c.origin_id,
                product_group_groups.c.child_id.label("node_id"),
                reach.c.origin_name,
            ).join(reach, product_group_groups.c.parent_id == reach.c.node_id)
        )
        return (
            await self._session.execute(select(reach.c.origin_name).where(reach.c.node_id.in_(parent_ids)).limit(1))
        ).scalar_one_or_none()

    async def list_product_ids_in_groups(self, workspace_id: UUID, group_ids: Sequence[UUID]) -> set[UUID]:
        if not group_ids:
            return set()
        tree_ids = set(group_ids) | await self.list_descendant_ids(group_ids)
        query = (
            select(product_group_products.c.product_id)
            .join(products, products.c.id == product_group_products.c.product_id)
            .where(
                product_group_products.c.group_id.in_(tree_ids),
                products.c.workspace_id == workspace_id,
            )
        )
        return set((await self._session.execute(query)).scalars())

    async def list_descendant_ids(self, group_ids: Sequence[UUID]) -> set[UUID]:
        tree = (
            select(product_group_groups.c.child_id)
            .where(product_group_groups.c.parent_id.in_(group_ids))
            .cte("descendants", recursive=True)
        )
        tree = tree.union(
            select(product_group_groups.c.child_id).join(tree, product_group_groups.c.parent_id == tree.c.child_id)
        )
        return set((await self._session.execute(select(tree.c.child_id))).scalars())

    async def add_links(
        self, parent_ids: Sequence[UUID], product_ids: Sequence[UUID], group_ids: Sequence[UUID]
    ) -> None:
        if parent_ids and product_ids:
            rows = [{"group_id": parent, "product_id": item} for parent in parent_ids for item in product_ids]
            await self._session.execute(pg_insert(product_group_products).values(rows).on_conflict_do_nothing())
        if parent_ids and group_ids:
            rows = [{"parent_id": parent, "child_id": item} for parent in parent_ids for item in group_ids]
            await self._session.execute(pg_insert(product_group_groups).values(rows).on_conflict_do_nothing())

    async def remove_links(self, parent_id: UUID, product_ids: Sequence[UUID], group_ids: Sequence[UUID]) -> None:
        if product_ids:
            await self._session.execute(
                sa_delete(product_group_products).where(
                    product_group_products.c.group_id == parent_id,
                    product_group_products.c.product_id.in_(product_ids),
                )
            )
        if group_ids:
            await self._session.execute(
                sa_delete(product_group_groups).where(
                    product_group_groups.c.parent_id == parent_id, product_group_groups.c.child_id.in_(group_ids)
                )
            )
