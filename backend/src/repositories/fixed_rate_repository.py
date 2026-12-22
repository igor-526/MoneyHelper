from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Row, Select, func, insert, select, true, union_all
from sqlalchemy import delete as sa_delete
from sqlalchemy import update as sa_update
from sqlalchemy.ext.asyncio import AsyncSession

from core.entities import FixedRate
from core.schemas import FixedRateFilters, FixedRateObservation
from models import fixed_rates, wallets, workspace_wallets, workspaces


def _map_row(row: Row[Any]) -> FixedRate:
    return FixedRate.model_validate(row, from_attributes=True)


def _scope_wallets(workspace_id: UUID) -> Select[tuple[UUID]]:
    return (
        select(wallets.c.id)
        .join(workspace_wallets, workspace_wallets.c.wallet_id == wallets.c.id)
        .join(workspaces, workspaces.c.id == workspace_wallets.c.workspace_id)
        .where(workspaces.c.id == workspace_id, wallets.c.user_id == workspaces.c.user_id)
    )


class FixedRateRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, rate: FixedRate) -> FixedRate:
        await self._session.execute(insert(fixed_rates).values(rate.model_dump()))
        return rate

    async def get_by_id(self, rate_id: UUID, workspace_id: UUID) -> FixedRate | None:
        row = (
            await self._session.execute(
                select(fixed_rates).where(
                    fixed_rates.c.id == rate_id, fixed_rates.c.wallet_id.in_(_scope_wallets(workspace_id))
                )
            )
        ).first()
        return _map_row(row) if row is not None else None

    async def list(
        self, workspace_id: UUID, filters: FixedRateFilters, *, limit: int, offset: int
    ) -> tuple[list[FixedRate], int]:
        query = (
            select(fixed_rates)
            .join(wallets, fixed_rates.c.wallet_id == wallets.c.id)
            .where(fixed_rates.c.wallet_id.in_(_scope_wallets(workspace_id)))
        )
        if filters.wallet_id is not None:
            query = query.where(fixed_rates.c.wallet_id == filters.wallet_id)
        if filters.source_currency_id is not None:
            query = query.where(wallets.c.currency_id == filters.source_currency_id)
        if filters.target_currency_id is not None:
            query = query.where(fixed_rates.c.target_currency_id == filters.target_currency_id)
        if filters.date_from is not None:
            query = query.where(fixed_rates.c.occurred_at >= filters.date_from)
        if filters.date_to is not None:
            query = query.where(fixed_rates.c.occurred_at <= filters.date_to)
        total = (await self._session.execute(select(func.count()).select_from(query.subquery()))).scalar_one()
        rows = (
            await self._session.execute(
                query.order_by(fixed_rates.c.occurred_at.desc(), fixed_rates.c.id.desc()).limit(limit).offset(offset)
            )
        ).all()
        return [_map_row(row) for row in rows], total

    async def read_target(
        self,
        workspace_id: UUID,
        target_currency_id: UUID,
        *,
        wallet_id: UUID | None,
        date_from: datetime | None,
        date_to: datetime | None,
    ) -> Sequence[FixedRateObservation] | None:
        target = (
            select(fixed_rates.c.id, fixed_rates.c.wallet_id, fixed_rates.c.rate, fixed_rates.c.occurred_at)
            .join(wallets, wallets.c.id == fixed_rates.c.wallet_id)
            .where(
                fixed_rates.c.wallet_id.in_(_scope_wallets(workspace_id)),
                fixed_rates.c.target_currency_id == target_currency_id,
            )
        )
        exists = target.with_only_columns(fixed_rates.c.id, maintain_column_froms=True).limit(1).subquery()
        observations = target
        if wallet_id is not None:
            observations = observations.where(fixed_rates.c.wallet_id == wallet_id)
        if date_to is not None:
            observations = observations.where(fixed_rates.c.occurred_at <= date_to)
        if date_from is None:
            dated = observations.subquery()
        else:
            baseline = (
                observations.where(fixed_rates.c.occurred_at < date_from)
                .distinct(fixed_rates.c.wallet_id)
                .order_by(fixed_rates.c.wallet_id, fixed_rates.c.occurred_at.desc(), fixed_rates.c.id.desc())
                .subquery()
            )
            dated = union_all(observations.where(fixed_rates.c.occurred_at >= date_from), select(baseline)).subquery()
        rows = (await self._session.execute(select(dated).select_from(exists.outerjoin(dated, true())))).all()
        if not rows:
            return None
        return [
            FixedRateObservation(id=row.id, wallet_id=row.wallet_id, rate=row.rate, occurred_at=row.occurred_at)
            for row in rows
            if row.wallet_id is not None
        ]

    async def update(self, rate: FixedRate, workspace_id: UUID) -> FixedRate | None:
        updated = (
            await self._session.execute(
                sa_update(fixed_rates)
                .where(fixed_rates.c.id == rate.id, fixed_rates.c.wallet_id.in_(_scope_wallets(workspace_id)))
                .values(rate.model_dump(exclude={"id"}))
                .returning(fixed_rates.c.id)
            )
        ).first()
        return rate if updated is not None else None

    async def delete(self, rate_id: UUID, workspace_id: UUID) -> bool:
        deleted = (
            await self._session.execute(
                sa_delete(fixed_rates)
                .where(fixed_rates.c.id == rate_id, fixed_rates.c.wallet_id.in_(_scope_wallets(workspace_id)))
                .returning(fixed_rates.c.id)
            )
        ).first()
        return deleted is not None

    async def references_wallet(self, wallet_id: UUID) -> bool:
        references = select(fixed_rates.c.id).where(fixed_rates.c.wallet_id == wallet_id).exists()
        return (await self._session.execute(select(references))).scalar_one()
