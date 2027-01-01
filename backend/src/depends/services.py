from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from core.entities import CategoryType
from core.protocols.utils import ReceiptLLMProtocol
from core.services import (
    AnalyticsService,
    AuthService,
    CategoryService,
    CurrencyService,
    ExchangeRateHistoryService,
    ExchangeRateService,
    ExpenseBatchService,
    ExpenseEquivalentService,
    ExpensePositionService,
    ExpensePositionUnitService,
    ExpensePreviewConfirmationService,
    ExpensePreviewContextService,
    ExpensePreviewJobService,
    ExpensePreviewSubmissionService,
    FileService,
    FixedRateService,
    IconService,
    MoneyValidationService,
    OperationBatchService,
    OperationKindService,
    PositionAnalyticsService,
    ProductGroupService,
    ProductService,
    RateAveragingService,
    ReceiptPreviewService,
    ReceiptRecognitionService,
    TagService,
    TopupService,
    TransactionFilesService,
    TransactionService,
    WalletRateService,
    WalletService,
    WorkspaceService,
)
from core.strategies import CrossCurrencyTopupLegs, SameCurrencyTopupLegs
from depends.repositories import (
    CategoryRepositoryDep,
    CurrencyRepositoryDep,
    ExchangeRateRepositoryDep,
    ExpensePositionRepositoryDep,
    ExpensePositionUnitRepositoryDep,
    FileRepositoryDep,
    FixedRateRepositoryDep,
    IconRepositoryDep,
    ProductGroupRepositoryDep,
    ProductRepositoryDep,
    TransactionFileRepositoryDep,
    TransactionRepositoryDep,
    UserRepositoryDep,
    WalletRepositoryDep,
    WorkspaceRepositoryDep,
    get_category_repository,
    get_currency_repository,
    get_expense_batch_request_repository,
    get_expense_position_repository,
    get_expense_preview_job_repository,
    get_file_repository,
    get_transaction_file_repository,
    get_transaction_repository,
    get_wallet_repository,
    get_workspace_repository,
)
from depends.utils import (
    ExpensePreviewLimitsDep,
    FileMaxBytesDep,
    PasswordHasherDep,
    RegistrationEnabledDep,
    S3KeyPrefixDep,
    S3StorageDep,
    S3UrlBuilderDep,
    TokenServiceDep,
    get_ai_expense_image_mode,
    get_fiscal_receipt_client,
    get_receipt_extractor,
    get_receipt_recognition_options,
    get_s3_url_builder,
)
from utils.database import get_session

FunctionSessionDep = Annotated[AsyncSession, Depends(get_session, scope="function")]


def get_auth_service(
    users: UserRepositoryDep,
    hasher: PasswordHasherDep,
    tokens: TokenServiceDep,
    registration_enabled: RegistrationEnabledDep,
) -> AuthService:
    return AuthService(
        users=users,
        hasher=hasher,
        issuer=tokens,
        verifier=tokens,
        registration_enabled=registration_enabled,
    )


def get_category_service(categories: CategoryRepositoryDep, icons: IconRepositoryDep) -> CategoryService:
    return CategoryService(categories, icons)


def get_currency_service(currencies: CurrencyRepositoryDep) -> CurrencyService:
    return CurrencyService(currencies)


def get_icon_service(icons: IconRepositoryDep) -> IconService:
    return IconService(icons)


def get_exchange_rate_service(rates: ExchangeRateRepositoryDep) -> ExchangeRateService:
    return ExchangeRateService(rates)


def get_workspace_service(
    workspaces: WorkspaceRepositoryDep, currencies: CurrencyRepositoryDep, wallets: WalletRepositoryDep
) -> WorkspaceService:
    return WorkspaceService(workspaces, currencies, wallets)


def get_wallet_service(
    wallets: WalletRepositoryDep,
    currencies: CurrencyRepositoryDep,
    transactions: TransactionRepositoryDep,
    fixed_rates: FixedRateRepositoryDep,
    categories: CategoryRepositoryDep,
    workspaces: WorkspaceRepositoryDep,
    icons: IconRepositoryDep,
) -> WalletService:
    return WalletService(wallets, currencies, [transactions, fixed_rates], categories, workspaces, icons)


def get_wallet_rate_service(
    wallets: WalletRepositoryDep, workspaces: WorkspaceRepositoryDep, transactions: TransactionRepositoryDep
) -> WalletRateService:
    return WalletRateService(wallets, workspaces, RateAveragingService(transactions))


def get_fixed_rate_service(
    rates: FixedRateRepositoryDep,
    wallets: WalletRepositoryDep,
    workspaces: WorkspaceRepositoryDep,
    currencies: CurrencyRepositoryDep,
) -> FixedRateService:
    return FixedRateService(rates, wallets, workspaces, currencies)


def get_product_service(products: ProductRepositoryDep) -> ProductService:
    return ProductService(products)


def get_product_group_service(
    groups: ProductGroupRepositoryDep, products: ProductRepositoryDep
) -> ProductGroupService:
    return ProductGroupService(groups, products)


def get_tag_service(tags: TransactionRepositoryDep) -> TagService:
    return TagService(tags)


def get_file_service(
    files: FileRepositoryDep,
    storage: S3StorageDep,
    url_builder: S3UrlBuilderDep,
    max_bytes: FileMaxBytesDep,
    key_prefix: S3KeyPrefixDep,
) -> FileService:
    return FileService(
        files_reader=files,
        files_writer=files,
        storage=storage,
        url_builder=url_builder,
        key_prefix=key_prefix,
        max_bytes=max_bytes,
    )


def get_transaction_service(
    transactions: TransactionRepositoryDep,
    wallets: WalletRepositoryDep,
    categories: CategoryRepositoryDep,
    currencies: CurrencyRepositoryDep,
    workspaces: WorkspaceRepositoryDep,
    file_reader: FileRepositoryDep,
    transaction_files: TransactionFileRepositoryDep,
    url_builder: S3UrlBuilderDep,
    positions: ExpensePositionRepositoryDep,
) -> TransactionService:
    kinds = OperationKindService(transactions, categories)
    return TransactionService(
        transactions,
        wallets,
        categories,
        currencies,
        workspaces,
        batch=OperationBatchService(transactions, categories, kinds, CategoryType.EXPENSE),
        kinds=kinds,
        money=MoneyValidationService(currencies),
        files=TransactionFilesService(file_reader, transaction_files, url_builder),
        equivalent=ExpenseEquivalentService(transactions),
        positions=ExpensePositionService(positions),
    )


def get_topup_service(
    transactions: TransactionRepositoryDep,
    wallets: WalletRepositoryDep,
    categories: CategoryRepositoryDep,
    currencies: CurrencyRepositoryDep,
    workspaces: WorkspaceRepositoryDep,
    file_reader: FileRepositoryDep,
    transaction_files: TransactionFileRepositoryDep,
    url_builder: S3UrlBuilderDep,
) -> TopupService:
    kinds = OperationKindService(transactions, categories)
    return TopupService(
        transactions,
        wallets,
        categories,
        currencies,
        workspaces,
        (SameCurrencyTopupLegs(), CrossCurrencyTopupLegs()),
        batch=OperationBatchService(transactions, categories, kinds, CategoryType.INCOME),
        kinds=kinds,
        money=MoneyValidationService(currencies),
        files=TransactionFilesService(file_reader, transaction_files, url_builder),
    )


def get_analytics_service(
    transactions: TransactionRepositoryDep,
    currencies: CurrencyRepositoryDep,
    wallets: WalletRepositoryDep,
    workspaces: WorkspaceRepositoryDep,
) -> AnalyticsService:
    return AnalyticsService(transactions, currencies, wallets, workspaces, RateAveragingService(transactions))


def get_position_analytics_service(
    positions: ExpensePositionRepositoryDep,
    groups: ProductGroupRepositoryDep,
    transactions: TransactionRepositoryDep,
    currencies: CurrencyRepositoryDep,
    wallets: WalletRepositoryDep,
    workspaces: WorkspaceRepositoryDep,
) -> PositionAnalyticsService:
    return PositionAnalyticsService(
        positions, groups, currencies, wallets, workspaces, RateAveragingService(transactions)
    )


def get_exchange_rate_history_service(
    history: TransactionRepositoryDep,
    fixed_rates: FixedRateRepositoryDep,
    wallets: WalletRepositoryDep,
    workspaces: WorkspaceRepositoryDep,
) -> ExchangeRateHistoryService:
    return ExchangeRateHistoryService(history, fixed_rates, wallets, workspaces)


def _build_transaction_service(session: AsyncSession) -> TransactionService:
    return get_transaction_service(
        get_transaction_repository(session),
        get_wallet_repository(session),
        get_category_repository(session),
        get_currency_repository(session),
        get_workspace_repository(session),
        get_file_repository(session),
        get_transaction_file_repository(session),
        get_s3_url_builder(),
        get_expense_position_repository(session),
    )


async def get_expense_batch_service() -> AsyncGenerator[ExpenseBatchService]:
    async with asynccontextmanager(get_session)() as session:
        yield ExpenseBatchService(
            get_workspace_repository(session),
            get_expense_batch_request_repository(session),
            _build_transaction_service(session),
        )


def get_receipt_preview_service() -> ReceiptPreviewService:
    return ReceiptPreviewService()


def get_expense_preview_job_service(session: FunctionSessionDep) -> ExpensePreviewJobService:
    return ExpensePreviewJobService(get_expense_preview_job_repository(session), get_file_repository(session))


def get_expense_preview_confirmation_service(session: FunctionSessionDep) -> ExpensePreviewConfirmationService:
    return ExpensePreviewConfirmationService(
        get_expense_preview_job_repository(session), _build_transaction_service(session)
    )


def get_expense_preview_context_service(
    workspaces: WorkspaceRepositoryDep,
    wallets: WalletRepositoryDep,
    categories: CategoryRepositoryDep,
    currencies: CurrencyRepositoryDep,
) -> ExpensePreviewContextService:
    return ExpensePreviewContextService(workspaces, wallets, categories, currencies)


AnalyticsServiceDep = Annotated[AnalyticsService, Depends(get_analytics_service)]
PositionAnalyticsServiceDep = Annotated[PositionAnalyticsService, Depends(get_position_analytics_service)]
AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
CategoryServiceDep = Annotated[CategoryService, Depends(get_category_service)]
CurrencyServiceDep = Annotated[CurrencyService, Depends(get_currency_service)]
ExchangeRateHistoryServiceDep = Annotated[ExchangeRateHistoryService, Depends(get_exchange_rate_history_service)]
ExchangeRateServiceDep = Annotated[ExchangeRateService, Depends(get_exchange_rate_service)]
ExpenseBatchServiceDep = Annotated[ExpenseBatchService, Depends(get_expense_batch_service, scope="function")]
ExpensePreviewConfirmationServiceDep = Annotated[
    ExpensePreviewConfirmationService, Depends(get_expense_preview_confirmation_service)
]
ExpensePreviewJobServiceDep = Annotated[ExpensePreviewJobService, Depends(get_expense_preview_job_service)]
FileServiceDep = Annotated[FileService, Depends(get_file_service)]
FixedRateServiceDep = Annotated[FixedRateService, Depends(get_fixed_rate_service)]
IconServiceDep = Annotated[IconService, Depends(get_icon_service)]
ProductServiceDep = Annotated[ProductService, Depends(get_product_service)]
ProductGroupServiceDep = Annotated[ProductGroupService, Depends(get_product_group_service)]
TagServiceDep = Annotated[TagService, Depends(get_tag_service)]
TopupServiceDep = Annotated[TopupService, Depends(get_topup_service)]
TransactionServiceDep = Annotated[TransactionService, Depends(get_transaction_service)]
WalletRateServiceDep = Annotated[WalletRateService, Depends(get_wallet_rate_service)]
WalletServiceDep = Annotated[WalletService, Depends(get_wallet_service)]
WorkspaceServiceDep = Annotated[WorkspaceService, Depends(get_workspace_service)]


def get_expense_preview_submission_service(
    jobs: ExpensePreviewJobServiceDep,
    context: Annotated[ExpensePreviewContextService, Depends(get_expense_preview_context_service)],
    limits: ExpensePreviewLimitsDep,
) -> ExpensePreviewSubmissionService:
    return ExpensePreviewSubmissionService(jobs, context, limits)


ExpensePreviewSubmissionServiceDep = Annotated[
    ExpensePreviewSubmissionService, Depends(get_expense_preview_submission_service)
]


def get_expense_position_unit_service(repository: ExpensePositionUnitRepositoryDep) -> ExpensePositionUnitService:
    return ExpensePositionUnitService(repository)


ExpensePositionUnitServiceDep = Annotated[ExpensePositionUnitService, Depends(get_expense_position_unit_service)]


def get_receipt_recognition_service(llm: ReceiptLLMProtocol | None = None) -> ReceiptRecognitionService:
    batch_size, timeout = get_receipt_recognition_options()
    return ReceiptRecognitionService(
        llm or get_receipt_extractor(),
        get_fiscal_receipt_client(),
        get_receipt_preview_service(),
        batch_size,
        timeout,
        get_ai_expense_image_mode(),
    )
