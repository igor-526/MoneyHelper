from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from core.protocols import CurrencyRepository, IdGenerator, WalletRepository, WorkspaceRepository
from core.protocols.fixed_rate import FixedRateRepository
from core.services.fixed_rate import FixedRateService
from depends.currency import get_currency_repository
from depends.providers import get_id_generator
from depends.wallet import get_wallet_repository
from depends.workspace import get_workspace_repository
from repositories.fixed_rate import FixedRateRepository as SqlFixedRateRepository
from utils.database import get_session


def get_fixed_rate_repository(session: Annotated[AsyncSession, Depends(get_session)]) -> SqlFixedRateRepository:
    return SqlFixedRateRepository(session)


def get_fixed_rate_service(
    rates: Annotated[FixedRateRepository, Depends(get_fixed_rate_repository)],
    wallets: Annotated[WalletRepository, Depends(get_wallet_repository)],
    workspaces: Annotated[WorkspaceRepository, Depends(get_workspace_repository)],
    currencies: Annotated[CurrencyRepository, Depends(get_currency_repository)],
    ids: Annotated[IdGenerator, Depends(get_id_generator)],
) -> FixedRateService:
    return FixedRateService(rates, wallets, workspaces, currencies, ids)
