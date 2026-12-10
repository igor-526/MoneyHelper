from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from core.entities import Transaction
from core.schemas.expense_preview_job import (
    ExpensePreviewJobInput,
    ExpensePreviewJobResult,
    ExpensePreviewJobState,
    ExpensePreviewOut,
)


class ExpensePreviewJobRepository(Protocol):
    async def enqueue(
        self,
        *,
        job_id: UUID,
        workspace_id: UUID,
        user_id: UUID,
        key: UUID,
        fingerprint: str,
        data: ExpensePreviewJobInput,
        now: datetime,
    ) -> UUID: ...

    async def find_existing(self, workspace_id: UUID, user_id: UUID, key: UUID, fingerprint: str) -> UUID | None: ...

    async def read_state(self, workspace_id: UUID, user_id: UUID, job_id: UUID) -> ExpensePreviewJobState: ...

    async def read_result(self, workspace_id: UUID, user_id: UUID, job_id: UUID) -> ExpensePreviewOut: ...

    async def list_jobs(
        self, workspace_id: UUID, user_id: UUID, limit: int, offset: int
    ) -> tuple[list[ExpensePreviewJobState], int]: ...

    async def remove(self, workspace_id: UUID, user_id: UUID, job_id: UUID) -> None: ...


@dataclass(frozen=True, slots=True)
class LockedWalletSettings:
    currency: str
    workspace_currency: str
    auto_topup_category_id: UUID | None


class ExpensePreviewConfirmationRepository(Protocol):
    async def lock_wallet_settings(
        self, workspace_id: UUID, wallet_id: UUID, *, lock_workspace: bool
    ) -> LockedWalletSettings | None: ...

    async def lock_confirmation(
        self, workspace_id: UUID, user_id: UUID, job_id: UUID
    ) -> tuple[ExpensePreviewJobResult | None, UUID | None, str | None, list[UUID] | None]: ...

    async def list_file_ids(self, job_id: UUID) -> list[UUID]: ...

    async def mark_confirmed(
        self, job_id: UUID, key: UUID, fingerprint: str, expense_ids: list[UUID], confirmed_at: datetime
    ) -> None: ...


class ExpenseWriter(Protocol):
    async def create_transaction(
        self,
        workspace_id: UUID,
        *,
        wallet_id: UUID,
        category_id: UUID,
        amount: Decimal,
        occurred_at: datetime,
        comment: str | None,
        auto_topup_amount: Decimal | None,
        file_ids: Sequence[UUID] = (),
    ) -> Transaction: ...
