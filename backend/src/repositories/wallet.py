from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Row, ScalarSelect, func, insert, null, select
from sqlalchemy import delete as sa_delete
from sqlalchemy import update as sa_update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from core.entities import CategoryType, Wallet
from core.exceptions import ConflictError
from models import categories, transactions, wallets, workspace_wallets, workspaces

ALREADY_ATTACHED_MESSAGE = "Кошелёк уже подключён к воркспейсу"


def _workspace_count_expr() -> ScalarSelect[int]:
    ww_count = workspace_wallets.alias("ww_count")
    return (
        select(func.count())
        .select_from(ww_count)
        .where(ww_count.c.wallet_id == wallets.c.id)
        .correlate(wallets)
        .scalar_subquery()
    )


def _map_row(row: Row[Any]) -> Wallet:
    return Wallet(
        id=row.id,
        workspace_id=row.workspace_id,
        name=row.name,
        icon=row.icon,
        currency_id=row.currency_id,
        auto_topup_category_id=row.auto_topup_category_id,
        workspace_count=row.workspace_count,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


class WalletRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, wallet: Wallet) -> Wallet:
        ws = (
            await self._session.execute(
                select(workspaces.c.user_id, workspaces.c.currency_id)
                .where(workspaces.c.id == wallet.workspace_id)
                .with_for_update(key_share=True)
            )
        ).one()
        await self._session.execute(
            insert(wallets).values(
                id=wallet.id,
                user_id=ws.user_id,
                base_currency_id=ws.currency_id,
                name=wallet.name,
                icon=wallet.icon,
                currency_id=wallet.currency_id,
                created_at=wallet.created_at,
                updated_at=wallet.updated_at,
            )
        )
        await self._session.execute(
            insert(workspace_wallets).values(
                workspace_id=wallet.workspace_id,
                wallet_id=wallet.id,
                auto_topup_category_id=wallet.auto_topup_category_id,
            )
        )
        return wallet.model_copy(update={"workspace_count": 1})

    async def get_by_id(self, wallet_id: UUID, workspace_id: UUID, *, for_update: bool = False) -> Wallet | None:
        if for_update:
            locked = (
                await self._session.execute(
                    select(wallets.c.id)
                    .select_from(
                        workspace_wallets.join(wallets, wallets.c.id == workspace_wallets.c.wallet_id).join(
                            workspaces, workspaces.c.id == workspace_wallets.c.workspace_id
                        )
                    )
                    .where(
                        workspace_wallets.c.wallet_id == wallet_id,
                        workspace_wallets.c.workspace_id == workspace_id,
                        wallets.c.user_id == workspaces.c.user_id,
                    )
                    .with_for_update(of=wallets)
                )
            ).first()
            if locked is None:
                return None

        row = (
            await self._session.execute(
                select(
                    wallets.c.id,
                    workspace_wallets.c.workspace_id,
                    wallets.c.name,
                    wallets.c.icon,
                    wallets.c.currency_id,
                    workspace_wallets.c.auto_topup_category_id,
                    _workspace_count_expr().label("workspace_count"),
                    wallets.c.created_at,
                    wallets.c.updated_at,
                )
                .select_from(
                    workspace_wallets.join(wallets, wallets.c.id == workspace_wallets.c.wallet_id).join(
                        workspaces, workspaces.c.id == workspace_wallets.c.workspace_id
                    )
                )
                .where(
                    workspace_wallets.c.wallet_id == wallet_id,
                    workspace_wallets.c.workspace_id == workspace_id,
                    wallets.c.user_id == workspaces.c.user_id,
                )
            )
        ).first()
        return _map_row(row) if row is not None else None

    async def list_available(self, workspace_id: UUID, *, limit: int, offset: int) -> list[Wallet]:
        other_links = workspace_wallets.alias("other_links")
        current_links = workspace_wallets.alias("current_links")
        has_other = (
            select(other_links.c.wallet_id)
            .where(other_links.c.wallet_id == wallets.c.id, other_links.c.workspace_id != workspace_id)
            .exists()
        )
        has_current = (
            select(current_links.c.wallet_id)
            .where(current_links.c.wallet_id == wallets.c.id, current_links.c.workspace_id == workspace_id)
            .exists()
        )
        rows = (
            await self._session.execute(
                select(
                    wallets.c.id,
                    workspaces.c.id.label("workspace_id"),
                    wallets.c.name,
                    wallets.c.icon,
                    wallets.c.currency_id,
                    null().label("auto_topup_category_id"),
                    _workspace_count_expr().label("workspace_count"),
                    wallets.c.created_at,
                    wallets.c.updated_at,
                )
                .select_from(wallets.join(workspaces, workspaces.c.id == workspace_id))
                .where(
                    wallets.c.user_id == workspaces.c.user_id,
                    wallets.c.base_currency_id == workspaces.c.currency_id,
                    has_other,
                    ~has_current,
                )
                .order_by(wallets.c.created_at, wallets.c.id)
                .limit(limit)
                .offset(offset)
            )
        ).all()
        return [_map_row(row) for row in rows]

    async def count_available(self, workspace_id: UUID) -> int:
        other_links = workspace_wallets.alias("other_links")
        current_links = workspace_wallets.alias("current_links")
        has_other = (
            select(other_links.c.wallet_id)
            .where(other_links.c.wallet_id == wallets.c.id, other_links.c.workspace_id != workspace_id)
            .exists()
        )
        has_current = (
            select(current_links.c.wallet_id)
            .where(current_links.c.wallet_id == wallets.c.id, current_links.c.workspace_id == workspace_id)
            .exists()
        )
        return (
            await self._session.execute(
                select(func.count())
                .select_from(wallets.join(workspaces, workspaces.c.id == workspace_id))
                .where(
                    wallets.c.user_id == workspaces.c.user_id,
                    wallets.c.base_currency_id == workspaces.c.currency_id,
                    has_other,
                    ~has_current,
                )
            )
        ).scalar_one()

    async def list(self, workspace_id: UUID, *, limit: int, offset: int) -> list[Wallet]:
        rows = (
            await self._session.execute(
                select(
                    wallets.c.id,
                    workspace_wallets.c.workspace_id,
                    wallets.c.name,
                    wallets.c.icon,
                    wallets.c.currency_id,
                    workspace_wallets.c.auto_topup_category_id,
                    _workspace_count_expr().label("workspace_count"),
                    wallets.c.created_at,
                    wallets.c.updated_at,
                )
                .select_from(
                    workspace_wallets.join(wallets, wallets.c.id == workspace_wallets.c.wallet_id).join(
                        workspaces, workspaces.c.id == workspace_wallets.c.workspace_id
                    )
                )
                .where(
                    workspace_wallets.c.workspace_id == workspace_id,
                    wallets.c.user_id == workspaces.c.user_id,
                )
                .order_by(wallets.c.created_at, wallets.c.id)
                .limit(limit)
                .offset(offset)
            )
        ).all()
        return [_map_row(row) for row in rows]

    async def count(self, workspace_id: UUID) -> int:
        return (
            await self._session.execute(
                select(func.count())
                .select_from(
                    workspace_wallets.join(wallets, wallets.c.id == workspace_wallets.c.wallet_id).join(
                        workspaces, workspaces.c.id == workspace_wallets.c.workspace_id
                    )
                )
                .where(
                    workspace_wallets.c.workspace_id == workspace_id,
                    wallets.c.user_id == workspaces.c.user_id,
                )
            )
        ).scalar_one()

    async def get_for_attachment(
        self, wallet_id: UUID, workspace_id: UUID, *, for_update: bool = False
    ) -> Wallet | None:
        has_any_link = (
            select(workspace_wallets.c.wallet_id).where(workspace_wallets.c.wallet_id == wallets.c.id).exists()
        )
        if for_update:
            locked = (
                await self._session.execute(
                    select(wallets.c.id)
                    .select_from(wallets.join(workspaces, workspaces.c.id == workspace_id))
                    .where(
                        wallets.c.id == wallet_id,
                        wallets.c.user_id == workspaces.c.user_id,
                        has_any_link,
                    )
                    .with_for_update(of=wallets)
                )
            ).first()
            if locked is None:
                return None

        row = (
            await self._session.execute(
                select(
                    wallets.c.id,
                    workspaces.c.id.label("workspace_id"),
                    wallets.c.name,
                    wallets.c.icon,
                    wallets.c.currency_id,
                    null().label("auto_topup_category_id"),
                    _workspace_count_expr().label("workspace_count"),
                    wallets.c.created_at,
                    wallets.c.updated_at,
                )
                .select_from(wallets.join(workspaces, workspaces.c.id == workspace_id))
                .where(
                    wallets.c.id == wallet_id,
                    wallets.c.user_id == workspaces.c.user_id,
                    has_any_link,
                )
            )
        ).first()
        return _map_row(row) if row is not None else None

    async def get_base_currency_id(self, wallet_id: UUID) -> UUID | None:
        return (
            await self._session.execute(select(wallets.c.base_currency_id).where(wallets.c.id == wallet_id))
        ).scalar_one_or_none()

    async def attach(self, wallet_id: UUID, workspace_id: UUID, *, auto_topup_category_id: UUID | None) -> Wallet:
        try:
            await self._session.execute(
                insert(workspace_wallets).values(
                    workspace_id=workspace_id,
                    wallet_id=wallet_id,
                    auto_topup_category_id=auto_topup_category_id,
                )
            )
        except IntegrityError as exc:
            raise ConflictError(ALREADY_ATTACHED_MESSAGE) from exc
        wallet = await self.get_by_id(wallet_id, workspace_id)
        assert wallet is not None
        return wallet

    async def has_auto_topup(self, wallet_id: UUID) -> bool:
        return (
            await self._session.execute(
                select(
                    select(workspace_wallets.c.wallet_id)
                    .where(
                        workspace_wallets.c.wallet_id == wallet_id,
                        workspace_wallets.c.auto_topup_category_id.is_not(None),
                    )
                    .exists()
                )
            )
        ).scalar_one()

    async def get_currency_id_by_wallet(self, workspace_id: UUID) -> dict[UUID, UUID]:
        rows = await self._session.execute(
            select(wallets.c.id, wallets.c.currency_id)
            .select_from(
                workspace_wallets.join(wallets, wallets.c.id == workspace_wallets.c.wallet_id).join(
                    workspaces, workspaces.c.id == workspace_wallets.c.workspace_id
                )
            )
            .where(
                workspace_wallets.c.workspace_id == workspace_id,
                wallets.c.user_id == workspaces.c.user_id,
            )
        )
        return {row.id: row.currency_id for row in rows}

    async def update(
        self, wallet_id: UUID, workspace_id: UUID, *, name: str, icon: str, currency_id: UUID, now: datetime
    ) -> Wallet | None:
        linked = (
            select(workspace_wallets.c.wallet_id)
            .select_from(workspace_wallets.join(workspaces, workspaces.c.id == workspace_wallets.c.workspace_id))
            .where(
                workspace_wallets.c.wallet_id == wallets.c.id,
                workspace_wallets.c.workspace_id == workspace_id,
                wallets.c.user_id == workspaces.c.user_id,
            )
            .exists()
        )
        result = await self._session.execute(
            sa_update(wallets)
            .where(wallets.c.id == wallet_id, linked)
            .values(name=name, icon=icon, currency_id=currency_id, updated_at=now)
            .returning(wallets.c.id)
        )
        if result.first() is None:
            return None
        return await self.get_by_id(wallet_id, workspace_id)

    async def delete(self, wallet_id: UUID, workspace_id: UUID) -> bool:
        locked = (
            await self._session.execute(
                select(wallets.c.id)
                .select_from(
                    workspace_wallets.join(wallets, wallets.c.id == workspace_wallets.c.wallet_id).join(
                        workspaces, workspaces.c.id == workspace_wallets.c.workspace_id
                    )
                )
                .where(
                    workspace_wallets.c.wallet_id == wallet_id,
                    workspace_wallets.c.workspace_id == workspace_id,
                    wallets.c.user_id == workspaces.c.user_id,
                )
                .with_for_update(of=wallets)
            )
        ).first()
        if locked is None:
            return False

        has_link = (
            await self._session.execute(
                select(workspace_wallets.c.wallet_id).where(
                    workspace_wallets.c.workspace_id == workspace_id,
                    workspace_wallets.c.wallet_id == wallet_id,
                )
            )
        ).first()
        if has_link is None:
            return False

        link_count = (
            await self._session.execute(
                select(func.count()).select_from(workspace_wallets).where(workspace_wallets.c.wallet_id == wallet_id)
            )
        ).scalar_one()

        if link_count <= 1:
            await self._session.execute(sa_delete(wallets).where(wallets.c.id == wallet_id))
            return True

        income_category_ids = select(categories.c.id).where(
            categories.c.workspace_id == workspace_id,
            categories.c.type == CategoryType.INCOME,
        )
        await self._session.execute(
            sa_update(transactions)
            .where(
                transactions.c.workspace_id == workspace_id,
                transactions.c.wallet_id == wallet_id,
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
        await self._session.execute(
            sa_delete(transactions).where(
                transactions.c.workspace_id == workspace_id,
                transactions.c.wallet_id == wallet_id,
            )
        )
        await self._session.execute(
            sa_delete(workspace_wallets).where(
                workspace_wallets.c.workspace_id == workspace_id,
                workspace_wallets.c.wallet_id == wallet_id,
            )
        )
        return True
