from uuid import UUID

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.schemas import (
    ExchangeCurrency,
    ExchangeRate,
    FixedExchangeRate,
    WalletExchangeRate,
    WalletExchangeSource,
    WorkspaceExchangeSources,
)
from models import currencies, fixed_rates, transaction_legs, transactions, wallets, workspace_wallets, workspaces

from .transaction_repository import shared_topup_ids


class ExchangeRateRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def read_sources(self, workspace_id: UUID, user_id: UUID) -> WorkspaceExchangeSources | None:
        workspace_currency = currencies.alias("workspace_currency")
        wallet_currency = currencies.alias("wallet_currency")
        target_currency = currencies.alias("target_currency")
        workspace_leg = transaction_legs.alias("workspace_leg")
        wallet_leg = transaction_legs.alias("wallet_leg")
        owned_workspace = (
            select(workspaces.c.id, workspaces.c.currency_id)
            .where(workspaces.c.id == workspace_id, workspaces.c.user_id == user_id)
            .cte("owned_workspace")
        )
        foreign_wallets = (
            select(wallets.c.id, wallets.c.name, wallets.c.currency_id, workspace_wallets.c.workspace_id)
            .select_from(owned_workspace)
            .join(workspace_wallets, workspace_wallets.c.workspace_id == owned_workspace.c.id)
            .join(
                wallets,
                and_(
                    wallets.c.id == workspace_wallets.c.wallet_id,
                    wallets.c.user_id == user_id,
                    wallets.c.base_currency_id == owned_workspace.c.currency_id,
                    wallets.c.currency_id != owned_workspace.c.currency_id,
                ),
            )
            .cte("foreign_wallets")
        )
        latest_topup = (
            select(
                transactions.c.wallet_id,
                workspace_leg.c.amount.label("workspace_amount"),
                wallet_leg.c.amount.label("wallet_amount"),
            )
            .select_from(owned_workspace)
            .join(transactions, transactions.c.id.in_(shared_topup_ids(workspace_id)))
            .join(foreign_wallets, foreign_wallets.c.id == transactions.c.wallet_id)
            .join(
                workspace_leg,
                and_(
                    workspace_leg.c.transaction_id == transactions.c.id,
                    workspace_leg.c.currency_id == owned_workspace.c.currency_id,
                ),
            )
            .join(
                wallet_leg,
                and_(
                    wallet_leg.c.transaction_id == transactions.c.id,
                    wallet_leg.c.currency_id == foreign_wallets.c.currency_id,
                ),
            )
            .where(
                workspace_leg.c.amount > 0,
                wallet_leg.c.amount > 0,
            )
            .distinct(transactions.c.wallet_id)
            .order_by(transactions.c.wallet_id, transactions.c.occurred_at.desc(), transactions.c.id.desc())
            .subquery("latest_topup")
        )
        latest_fixed_rate = (
            select(fixed_rates.c.wallet_id, fixed_rates.c.target_currency_id, fixed_rates.c.rate)
            .join(foreign_wallets, foreign_wallets.c.id == fixed_rates.c.wallet_id)
            .distinct(fixed_rates.c.wallet_id, fixed_rates.c.target_currency_id)
            .order_by(
                fixed_rates.c.wallet_id,
                fixed_rates.c.target_currency_id,
                fixed_rates.c.occurred_at.desc(),
                fixed_rates.c.id.desc(),
            )
            .subquery("latest_fixed_rate")
        )

        rows = (
            await self._session.execute(
                select(
                    workspace_currency.c.id.label("workspace_currency_id"),
                    workspace_currency.c.code.label("workspace_currency_code"),
                    wallet_currency.c.id.label("wallet_currency_id"),
                    wallet_currency.c.code.label("wallet_currency_code"),
                    foreign_wallets.c.id.label("wallet_id"),
                    foreign_wallets.c.name.label("wallet_name"),
                    latest_topup.c.workspace_amount,
                    latest_topup.c.wallet_amount,
                    target_currency.c.id.label("target_currency_id"),
                    target_currency.c.code.label("target_currency_code"),
                    latest_fixed_rate.c.rate.label("fixed_rate"),
                )
                .select_from(owned_workspace)
                .join(workspace_currency, workspace_currency.c.id == owned_workspace.c.currency_id)
                .outerjoin(foreign_wallets, foreign_wallets.c.workspace_id == owned_workspace.c.id)
                .outerjoin(wallet_currency, wallet_currency.c.id == foreign_wallets.c.currency_id)
                .outerjoin(latest_topup, latest_topup.c.wallet_id == foreign_wallets.c.id)
                .outerjoin(latest_fixed_rate, latest_fixed_rate.c.wallet_id == foreign_wallets.c.id)
                .outerjoin(target_currency, target_currency.c.id == latest_fixed_rate.c.target_currency_id)
                .order_by(foreign_wallets.c.id, target_currency.c.code)
            )
        ).all()
        if not rows:
            return None

        workspace = rows[0]
        sources: dict[UUID, WalletExchangeSource] = {}
        for row in rows:
            if row.wallet_id is None:
                continue
            if row.wallet_id not in sources:
                sources[row.wallet_id] = WalletExchangeSource(
                    currency=ExchangeCurrency(id=row.wallet_currency_id, code=row.wallet_currency_code),
                    wallet=WalletExchangeRate(
                        id=row.wallet_id,
                        name=row.wallet_name,
                        rate=(
                            ExchangeRate(workspace_amount=row.workspace_amount, wallet_amount=row.wallet_amount)
                            if row.workspace_amount is not None
                            else None
                        ),
                    ),
                )
            if row.target_currency_id is not None:
                sources[row.wallet_id].wallet.fixed_rates.append(
                    FixedExchangeRate(
                        target_currency=ExchangeCurrency(id=row.target_currency_id, code=row.target_currency_code),
                        rate=row.fixed_rate,
                    )
                )

        return WorkspaceExchangeSources(
            workspace_currency=ExchangeCurrency(
                id=workspace.workspace_currency_id, code=workspace.workspace_currency_code
            ),
            sources=list(sources.values()),
        )
