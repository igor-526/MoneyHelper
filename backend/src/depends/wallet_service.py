from typing import Annotated

from fastapi import Depends

from core.protocols import (
    CategoryRepository,
    Clock,
    CurrencyRepository,
    IdGenerator,
    TransactionRepository,
    WalletRepository,
    WalletUsageChecker,
    WorkspaceRepository,
)
from core.services.wallet import WalletService
from depends.category import get_category_repository
from depends.currency import get_currency_repository
from depends.fixed_rate import get_fixed_rate_repository
from depends.providers import get_clock, get_id_generator
from depends.transaction import get_transaction_repository
from depends.wallet import get_wallet_repository
from depends.workspace import get_workspace_repository


def get_wallet_service(
    wallets: Annotated[WalletRepository, Depends(get_wallet_repository)],
    currencies: Annotated[CurrencyRepository, Depends(get_currency_repository)],
    transactions: Annotated[TransactionRepository, Depends(get_transaction_repository)],
    fixed_rates: Annotated[WalletUsageChecker, Depends(get_fixed_rate_repository)],
    clock: Annotated[Clock, Depends(get_clock)],
    ids: Annotated[IdGenerator, Depends(get_id_generator)],
    categories: Annotated[CategoryRepository, Depends(get_category_repository)],
    workspaces: Annotated[WorkspaceRepository, Depends(get_workspace_repository)],
) -> WalletService:
    return WalletService(wallets, currencies, [transactions, fixed_rates], clock, ids, categories, workspaces)
