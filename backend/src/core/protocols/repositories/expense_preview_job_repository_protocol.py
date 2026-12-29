from datetime import datetime
from typing import Protocol
from uuid import UUID

from core.schemas import ExpensePreviewJobInput, ExpensePreviewJobResult, LockedWalletSettings
from core.schemas.api import ExpensePreviewJobState, ExpensePreviewOut


class ExpensePreviewJobRepositoryProtocol(Protocol):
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

    async def retry(
        self, workspace_id: UUID, user_id: UUID, job_id: UUID, now: datetime, *, qr_enabled: bool, llm_enabled: bool
    ) -> None: ...

    async def begin_refine(
        self, workspace_id: UUID, user_id: UUID, job_id: UUID, comment: str, now: datetime
    ) -> None: ...


class ExpensePreviewConfirmationRepositoryProtocol(Protocol):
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
