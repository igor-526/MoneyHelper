from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from repositories import (
    CategoryRepository,
    CurrencyRepository,
    ExchangeRateRepository,
    ExpenseBatchRequestRepository,
    ExpensePositionRepository,
    ExpensePositionUnitRepository,
    ExpensePreviewJobRepository,
    FileRepository,
    FixedRateRepository,
    IconRepository,
    ProductGroupRepository,
    ProductRepository,
    SeedingLockRepository,
    TransactionFileRepository,
    TransactionRepository,
    UserRepository,
    WalletRepository,
    WorkspaceRepository,
)
from utils.database import get_session

SessionDep = Annotated[AsyncSession, Depends(get_session)]


def get_category_repository(session: SessionDep) -> CategoryRepository:
    return CategoryRepository(session)


def get_currency_repository(session: SessionDep) -> CurrencyRepository:
    return CurrencyRepository(session)


def get_exchange_rate_repository(session: SessionDep) -> ExchangeRateRepository:
    return ExchangeRateRepository(session)


def get_expense_batch_request_repository(session: SessionDep) -> ExpenseBatchRequestRepository:
    return ExpenseBatchRequestRepository(session)


def get_expense_position_repository(session: SessionDep) -> ExpensePositionRepository:
    return ExpensePositionRepository(session)


def get_expense_preview_job_repository(session: SessionDep) -> ExpensePreviewJobRepository:
    return ExpensePreviewJobRepository(session)


def get_file_repository(session: SessionDep) -> FileRepository:
    return FileRepository(session)


def get_fixed_rate_repository(session: SessionDep) -> FixedRateRepository:
    return FixedRateRepository(session)


def get_icon_repository(session: SessionDep) -> IconRepository:
    return IconRepository(session)


def get_product_group_repository(session: SessionDep) -> ProductGroupRepository:
    return ProductGroupRepository(session)


def get_product_repository(session: SessionDep) -> ProductRepository:
    return ProductRepository(session)


def get_seeding_lock_repository(session: SessionDep) -> SeedingLockRepository:
    return SeedingLockRepository(session)


def get_transaction_file_repository(session: SessionDep) -> TransactionFileRepository:
    return TransactionFileRepository(session)


def get_transaction_repository(session: SessionDep) -> TransactionRepository:
    return TransactionRepository(session)


def get_user_repository(session: SessionDep) -> UserRepository:
    return UserRepository(session)


def get_wallet_repository(session: SessionDep) -> WalletRepository:
    return WalletRepository(session)


def get_workspace_repository(session: SessionDep) -> WorkspaceRepository:
    return WorkspaceRepository(session)


CategoryRepositoryDep = Annotated[CategoryRepository, Depends(get_category_repository)]
CurrencyRepositoryDep = Annotated[CurrencyRepository, Depends(get_currency_repository)]
ExchangeRateRepositoryDep = Annotated[ExchangeRateRepository, Depends(get_exchange_rate_repository)]
ExpensePositionRepositoryDep = Annotated[ExpensePositionRepository, Depends(get_expense_position_repository)]
FileRepositoryDep = Annotated[FileRepository, Depends(get_file_repository)]
FixedRateRepositoryDep = Annotated[FixedRateRepository, Depends(get_fixed_rate_repository)]
IconRepositoryDep = Annotated[IconRepository, Depends(get_icon_repository)]
ProductGroupRepositoryDep = Annotated[ProductGroupRepository, Depends(get_product_group_repository)]
ProductRepositoryDep = Annotated[ProductRepository, Depends(get_product_repository)]
TransactionFileRepositoryDep = Annotated[TransactionFileRepository, Depends(get_transaction_file_repository)]
TransactionRepositoryDep = Annotated[TransactionRepository, Depends(get_transaction_repository)]
UserRepositoryDep = Annotated[UserRepository, Depends(get_user_repository)]
WalletRepositoryDep = Annotated[WalletRepository, Depends(get_wallet_repository)]
WorkspaceRepositoryDep = Annotated[WorkspaceRepository, Depends(get_workspace_repository)]


def get_expense_position_unit_repository(session: SessionDep) -> ExpensePositionUnitRepository:
    return ExpensePositionUnitRepository(session)


ExpensePositionUnitRepositoryDep = Annotated[
    ExpensePositionUnitRepository, Depends(get_expense_position_unit_repository)
]
