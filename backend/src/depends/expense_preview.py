from dataclasses import dataclass
from typing import Annotated, Protocol
from uuid import UUID

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from core.exceptions import NotFoundError
from core.protocols.receipt_extractor import ReceiptExtractor
from core.services.expense_preview import ExpensePreviewContext
from core.services.expense_preview_context import ExpensePreviewContextReader
from core.services.expense_preview_job import ExpensePreviewConfirmationService, ExpensePreviewJobService
from depends.category import get_category_repository
from depends.currency import get_currency_repository
from depends.file import get_file_repository, get_file_url_builder, get_transaction_file_repository
from depends.providers import get_clock, get_id_generator, get_operation_clock
from depends.transaction import get_transaction_repository, get_transaction_service
from depends.wallet import get_wallet_repository
from depends.workspace import get_workspace_repository
from repositories.category import CategoryRepository
from repositories.currency import CurrencyRepository
from repositories.expense_preview_job import ExpensePreviewJobRepository
from repositories.wallet import WalletRepository
from repositories.workspace import WorkspaceRepository
from settings import settings
from utils.database import SessionFactory, get_session
from utils.openai_receipt_extractor import OpenAIReceiptExtractor, OpenAIReceiptOptions


@dataclass(frozen=True, slots=True)
class ExpensePreviewLimits:
    body_bytes: int
    image_bytes: int
    image_pixels: int


def is_expense_preview_enabled() -> bool:
    return bool(settings.ai_expense_api_key.get_secret_value().strip()) and settings.s3_configured


def get_expense_recognizer() -> ReceiptExtractor:
    return OpenAIReceiptExtractor(
        OpenAIReceiptOptions(
            api_key=settings.ai_expense_api_key.get_secret_value().strip(),
            base_url=str(settings.ai_expense_base_url),
            model=settings.ai_expense_model,
            temperature=settings.ai_expense_temperature,
            max_output_tokens=settings.ai_expense_max_output_tokens,
            max_response_bytes=settings.ai_expense_max_response_bytes,
            max_image_bytes=settings.ai_expense_provider_image_bytes,
            timeout=settings.ai_expense_timeout,
        )
    )


def get_expense_preview_limits() -> ExpensePreviewLimits:
    return ExpensePreviewLimits(
        body_bytes=settings.ai_expense_max_body_bytes,
        image_bytes=settings.ai_expense_max_image_bytes,
        image_pixels=settings.ai_expense_max_image_pixels,
    )


def require_expense_preview_enabled(enabled: Annotated[bool, Depends(is_expense_preview_enabled)]) -> None:
    if not enabled:
        raise NotFoundError("Распознавание расходов отключено")


def get_expense_preview_job_service(
    session: Annotated[AsyncSession, Depends(get_session, scope="function")],
) -> ExpensePreviewJobService:
    return ExpensePreviewJobService(
        ExpensePreviewJobRepository(session),
        get_clock(),
        get_id_generator(),
    )


def get_expense_preview_confirmation_service(
    session: Annotated[AsyncSession, Depends(get_session, scope="function")],
) -> ExpensePreviewConfirmationService:
    clock = get_clock()
    file_repo = get_file_repository(session)
    expenses = get_transaction_service(
        get_transaction_repository(session),
        get_wallet_repository(session),
        get_category_repository(session),
        get_currency_repository(session),
        clock,
        get_operation_clock(),
        get_id_generator(),
        get_workspace_repository(session),
        file_repo,
        get_transaction_file_repository(session),
        get_file_url_builder(),
    )
    return ExpensePreviewConfirmationService(ExpensePreviewJobRepository(session), expenses, clock)


class ExpensePreviewContextLoader(Protocol):
    async def __call__(
        self, workspace_id: UUID, user_id: UUID, wallet_id: UUID, category_ids: list[UUID]
    ) -> ExpensePreviewContext: ...


async def _load_expense_preview_context(
    workspace_id: UUID, user_id: UUID, wallet_id: UUID, category_ids: list[UUID]
) -> ExpensePreviewContext:
    async with SessionFactory() as session:
        reader = ExpensePreviewContextReader(
            WorkspaceRepository(session),
            WalletRepository(session),
            CategoryRepository(session),
            CurrencyRepository(session),
        )
        return await reader.read(workspace_id, user_id, wallet_id, category_ids)


def get_expense_preview_context_loader() -> ExpensePreviewContextLoader:
    return _load_expense_preview_context
