from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, Row, Select, exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.entities import ProductGroup, ProductStats
from models import (
    currencies,
    expense_positions,
    product_group_products,
    product_groups,
    products,
    transaction_legs,
    transactions,
)


def _visible_positions() -> Select[Any]:
    leg_currency = (
        select(transaction_legs.c.transaction_id, transaction_legs.c.currency_id)
        .distinct(transaction_legs.c.transaction_id)
        .order_by(transaction_legs.c.transaction_id)
        .subquery("leg_currency")
    )
    return (
        select(
            expense_positions.c.product_id,
            expense_positions.c.id.label("position_id"),
            transactions.c.id.label("transaction_id"),
            expense_positions.c.amount,
            expense_positions.c.quantity,
            expense_positions.c.unit,
            transactions.c.occurred_at,
            currencies.c.code.label("currency_code"),
        )
        .select_from(
            expense_positions.join(transactions, transactions.c.id == expense_positions.c.transaction_id)
            .join(leg_currency, leg_currency.c.transaction_id == transactions.c.id)
            .join(currencies, currencies.c.id == leg_currency.c.currency_id)
        )
        .where(
            transactions.c.workspace_id.is_not(None),
            transactions.c.is_rate_only.is_(False),
            transactions.c.exclude_from_analytics.is_(False),
        )
    )


def _stats_query() -> Select[Any]:
    visible = _visible_positions().subquery("visible_positions")
    counts = (
        select(visible.c.product_id, func.count().label("purchase_count"))
        .group_by(visible.c.product_id)
        .subquery("position_counts")
    )
    last = (
        select(visible)
        .distinct(visible.c.product_id)
        .order_by(
            visible.c.product_id,
            visible.c.occurred_at.desc(),
            visible.c.transaction_id.desc(),
            visible.c.position_id.desc(),
        )
        .subquery("last_positions")
    )
    memberships = (
        select(product_group_products.c.product_id, func.count().label("group_count"))
        .group_by(product_group_products.c.product_id)
        .subquery("product_memberships")
    )
    return select(
        products,
        func.coalesce(counts.c.purchase_count, 0).label("purchase_count"),
        last.c.occurred_at.label("last_purchase_date"),
        last.c.amount.label("last_amount"),
        last.c.quantity.label("last_quantity"),
        last.c.unit.label("last_unit"),
        last.c.currency_code.label("last_currency_code"),
        func.coalesce(memberships.c.group_count, 0).label("group_count"),
    ).select_from(
        products.outerjoin(counts, counts.c.product_id == products.c.id)
        .outerjoin(last, last.c.product_id == products.c.id)
        .outerjoin(memberships, memberships.c.product_id == products.c.id)
    )


def _map_stats(row: Row[Any]) -> ProductStats:
    last_amount: Decimal | None = row.last_amount
    last_date: datetime | None = row.last_purchase_date
    return ProductStats(
        id=row.id,
        workspace_id=row.workspace_id,
        name=row.name,
        created_at=row.created_at,
        purchase_count=row.purchase_count,
        last_purchase_date=last_date,
        last_amount=last_amount,
        last_quantity=row.last_quantity,
        last_unit=row.last_unit,
        last_currency_code=row.last_currency_code,
        group_count=row.group_count,
    )


class ProductRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_products(
        self,
        workspace_id: UUID,
        *,
        search: str | None,
        ungrouped: bool,
        group_id: UUID | None,
        limit: int | None,
        offset: int,
    ) -> tuple[list[ProductStats], int]:
        conditions: list[ColumnElement[bool]] = [products.c.workspace_id == workspace_id]
        if search:
            conditions.append(products.c.name.icontains(search, autoescape=True))
        if ungrouped:
            conditions.append(~exists().where(product_group_products.c.product_id == products.c.id))
        if group_id is not None:
            conditions.append(
                exists().where(
                    product_group_products.c.product_id == products.c.id, product_group_products.c.group_id == group_id
                )
            )
        total = (
            await self._session.execute(select(func.count()).select_from(products).where(*conditions))
        ).scalar_one()
        query = _stats_query().where(*conditions).order_by(products.c.created_at, products.c.id).offset(offset)
        if limit is not None:
            query = query.limit(limit)
        rows = (await self._session.execute(query)).all()
        return [_map_stats(row) for row in rows], total

    async def get_stats(self, product_id: UUID, workspace_id: UUID) -> ProductStats | None:
        query = _stats_query().where(products.c.id == product_id, products.c.workspace_id == workspace_id)
        row = (await self._session.execute(query)).first()
        return _map_stats(row) if row is not None else None

    async def list_groups(self, product_id: UUID, workspace_id: UUID) -> list[ProductGroup]:
        query = (
            select(product_groups)
            .join(product_group_products, product_group_products.c.group_id == product_groups.c.id)
            .where(product_group_products.c.product_id == product_id, product_groups.c.workspace_id == workspace_id)
            .order_by(product_groups.c.created_at, product_groups.c.id)
        )
        rows = (await self._session.execute(query)).all()
        return [
            ProductGroup(id=row.id, workspace_id=row.workspace_id, name=row.name, created_at=row.created_at)
            for row in rows
        ]
