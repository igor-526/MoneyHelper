from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from core.services.expense_batch_create import ExpenseBatchService
from depends.category import get_category_repository
from depends.currency import get_currency_repository
from depends.file import get_file_repository, get_file_url_builder, get_transaction_file_repository
from depends.providers import get_clock, get_id_generator, get_operation_clock
from depends.transaction import get_transaction_repository, get_transaction_service
from depends.wallet import get_wallet_repository
from depends.workspace import get_workspace_repository
from repositories.expense_batch_request import ExpenseBatchRequestRepository
from utils.database import get_session


async def get_expense_batch_service() -> AsyncIterator[ExpenseBatchService]:
    async with asynccontextmanager(get_session)() as session:
        workspaces = get_workspace_repository(session)
        file_repo = get_file_repository(session)
        transactions = get_transaction_service(
            get_transaction_repository(session),
            get_wallet_repository(session),
            get_category_repository(session),
            get_currency_repository(session),
            get_clock(),
            get_operation_clock(),
            get_id_generator(),
            workspaces,
            file_repo,
            get_transaction_file_repository(session),
            get_file_url_builder(),
        )
        yield ExpenseBatchService(workspaces, ExpenseBatchRequestRepository(session), transactions)
