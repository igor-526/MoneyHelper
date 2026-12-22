from datetime import date, datetime
from decimal import Decimal
from unittest.mock import Mock, create_autospec
from uuid import UUID, uuid4

from core.schemas import (
    ExpensePreviewJobResult,
    LockedWalletSettings,
)
from core.schemas.api import (
    ExpensePreviewBlock,
    ExpensePreviewConfirm,
    ExpensePreviewConfirmBlock,
    ExpensePreviewConfirmItem,
    ExpensePreviewItem,
)
from core.services import ExpensePreviewConfirmationService, TransactionService


async def test_confirmation_attaches_all_job_files_to_every_created_expense() -> None:
    ws_id, user_id, job_id, wallet_id = uuid4(), uuid4(), uuid4(), uuid4()
    cat1, cat2 = uuid4(), uuid4()
    f1, f2 = uuid4(), uuid4()
    preview_result = ExpensePreviewJobResult(
        wallet_id=wallet_id,
        wallet_amount=Decimal("30"),
        currency="RUB",
        blocks=[
            ExpensePreviewBlock(
                id="b1",
                occurred_at=date(2026, 12, 10),
                currency="RUB",
                receipt_total=Decimal("10"),
                items=[ExpensePreviewItem(category_id=cat1, amount=Decimal("10"))],
                needs_wallet_amount=False,
            ),
            ExpensePreviewBlock(
                id="b2",
                occurred_at=date(2026, 12, 10),
                currency="RUB",
                receipt_total=Decimal("20"),
                items=[ExpensePreviewItem(category_id=cat2, amount=Decimal("20"))],
                needs_wallet_amount=False,
            ),
        ],
        warnings=[],
    )

    class StubConfirmRepo:
        def __init__(self) -> None:
            self.confirmed = False

        async def lock_confirmation(
            self, workspace_id: UUID, user_id: UUID, job_id: UUID
        ) -> tuple[ExpensePreviewJobResult | None, UUID | None, str | None, list[UUID] | None]:
            return preview_result, None, None, None

        async def lock_wallet_settings(
            self, workspace_id: UUID, wallet_id: UUID, *, lock_workspace: bool
        ) -> LockedWalletSettings:
            return LockedWalletSettings(currency="RUB", workspace_currency="RUB", auto_topup_category_id=None)

        async def list_file_ids(self, job_id: UUID) -> list[UUID]:
            return [f1, f2]

        async def mark_confirmed(
            self, job_id: UUID, key: UUID, fingerprint: str, expense_ids: list[UUID], confirmed_at: datetime
        ) -> None:
            self.confirmed = True

    repo = StubConfirmRepo()
    writer = create_autospec(TransactionService, instance=True)
    expected_ids = [uuid4(), uuid4()]
    writer.create_transaction.side_effect = [Mock(id=expense_id) for expense_id in expected_ids]
    service = ExpensePreviewConfirmationService(repo, writer)
    body = ExpensePreviewConfirm(
        blocks=[
            ExpensePreviewConfirmBlock(
                id="b1",
                occurred_at=date(2026, 12, 10),
                wallet_amount=Decimal("10"),
                items=[ExpensePreviewConfirmItem(category_id=cat1, amount=Decimal("10"))],
            ),
            ExpensePreviewConfirmBlock(
                id="b2",
                occurred_at=date(2026, 12, 10),
                wallet_amount=Decimal("20"),
                items=[ExpensePreviewConfirmItem(category_id=cat2, amount=Decimal("20"))],
            ),
        ]
    )
    created_ids = await service.confirm(ws_id, user_id, job_id, uuid4(), body)
    assert created_ids == expected_ids
    assert [call.kwargs["file_ids"] for call in writer.create_transaction.await_args_list] == [[f1, f2], [f1, f2]]
    assert repo.confirmed is True
