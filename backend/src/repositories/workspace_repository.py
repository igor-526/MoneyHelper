from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Row, func, insert, select
from sqlalchemy import delete as sa_delete
from sqlalchemy import update as sa_update
from sqlalchemy.ext.asyncio import AsyncSession

from core.entities import CategoryType, Workspace
from models import categories, transactions, wallets, workspace_wallets, workspaces


def _map_row(row: Row[Any]) -> Workspace:
    return Workspace(
        id=row.id,
        user_id=row.user_id,
        name=row.name,
        currency_id=row.currency_id,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


class WorkspaceRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, workspace: Workspace) -> Workspace:
        await self._session.execute(
            insert(workspaces).values(
                id=workspace.id,
                user_id=workspace.user_id,
                name=workspace.name,
                currency_id=workspace.currency_id,
                created_at=workspace.created_at,
                updated_at=workspace.updated_at,
            )
        )
        return workspace

    async def get_by_id(self, workspace_id: UUID, user_id: UUID, *, for_update: bool = False) -> Workspace | None:
        query = select(workspaces).where(workspaces.c.id == workspace_id, workspaces.c.user_id == user_id)
        if for_update:
            query = query.with_for_update(key_share=True)
        row = (await self._session.execute(query)).first()
        return _map_row(row) if row is not None else None

    async def get_currency_id(self, workspace_id: UUID, *, for_share: bool = False) -> UUID | None:
        query = select(workspaces.c.currency_id).where(workspaces.c.id == workspace_id)
        if for_share:
            query = query.with_for_update(read=True)
        return (await self._session.execute(query)).scalar_one_or_none()

    async def list(self, user_id: UUID, *, limit: int, offset: int) -> list[Workspace]:
        rows = (
            await self._session.execute(
                select(workspaces)
                .where(workspaces.c.user_id == user_id)
                .order_by(workspaces.c.created_at, workspaces.c.id)
                .limit(limit)
                .offset(offset)
            )
        ).all()
        return [_map_row(row) for row in rows]

    async def count(self, user_id: UUID) -> int:
        return (
            await self._session.execute(
                select(func.count()).select_from(workspaces).where(workspaces.c.user_id == user_id)
            )
        ).scalar_one()

    async def update(
        self, workspace_id: UUID, user_id: UUID, *, name: str, currency_id: UUID, now: datetime
    ) -> Workspace | None:
        result = await self._session.execute(
            sa_update(workspaces)
            .where(workspaces.c.id == workspace_id, workspaces.c.user_id == user_id)
            .values(name=name, currency_id=currency_id, updated_at=now)
            .returning(workspaces)
        )
        row = result.first()
        return _map_row(row) if row is not None else None

    async def delete(self, workspace_id: UUID, user_id: UUID) -> bool:
        locked_workspace = (
            await self._session.execute(
                select(workspaces.c.id)
                .where(workspaces.c.id == workspace_id, workspaces.c.user_id == user_id)
                .with_for_update()
            )
        ).first()
        if locked_workspace is None:
            return False

        wallet_ids = list(
            (
                await self._session.execute(
                    select(wallets.c.id)
                    .select_from(workspace_wallets.join(wallets, wallets.c.id == workspace_wallets.c.wallet_id))
                    .where(workspace_wallets.c.workspace_id == workspace_id)
                    .order_by(wallets.c.id)
                    .with_for_update(of=wallets)
                )
            ).scalars()
        )
        if wallet_ids:
            shared_ids = set(
                (
                    await self._session.execute(
                        select(workspace_wallets.c.wallet_id)
                        .where(
                            workspace_wallets.c.wallet_id.in_(wallet_ids),
                            workspace_wallets.c.workspace_id != workspace_id,
                        )
                        .distinct()
                    )
                ).scalars()
            )
            solo_ids = [wallet_id for wallet_id in wallet_ids if wallet_id not in shared_ids]
            if shared_ids:
                income_category_ids = select(categories.c.id).where(
                    categories.c.workspace_id == workspace_id,
                    categories.c.type == CategoryType.INCOME,
                )
                await self._session.execute(
                    sa_update(transactions)
                    .where(
                        transactions.c.workspace_id == workspace_id,
                        transactions.c.wallet_id.in_(shared_ids),
                        transactions.c.is_rate_only.is_(False),
                        transactions.c.category_id.in_(income_category_ids),
                    )
                    .values(
                        is_rate_only=True,
                        workspace_id=None,
                        category_id=None,
                        linked_expense_id=None,
                        tags=[],
                    )
                )
            await self._session.execute(sa_delete(transactions).where(transactions.c.workspace_id == workspace_id))
            if solo_ids:
                await self._session.execute(sa_delete(wallets).where(wallets.c.id.in_(solo_ids)))
            await self._session.execute(
                sa_delete(workspace_wallets).where(workspace_wallets.c.workspace_id == workspace_id)
            )

        result = await self._session.execute(
            sa_delete(workspaces)
            .where(workspaces.c.id == workspace_id, workspaces.c.user_id == user_id)
            .returning(workspaces.c.id)
        )
        return result.first() is not None
