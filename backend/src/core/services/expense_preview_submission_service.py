from uuid import UUID

from core.schemas import ExpensePreviewJobInput, ExpensePreviewLimits
from core.schemas.api import ExpensePreviewInput, ExpensePreviewJobRequest

from .expense_preview_context_service import ExpensePreviewContextService
from .expense_preview_job_service import ExpensePreviewJobService


class ExpensePreviewSubmissionService:
    def __init__(
        self, jobs: ExpensePreviewJobService, context: ExpensePreviewContextService, limits: ExpensePreviewLimits
    ) -> None:
        self._jobs = jobs
        self._context = context
        self._limits = limits

    async def submit(self, workspace_id: UUID, user_id: UUID, key: UUID, body: ExpensePreviewInput) -> UUID:
        files = await self._jobs.validate_files(
            workspace_id,
            body.file_ids,
            max_image_bytes=self._limits.image_bytes,
            max_image_pixels=self._limits.image_pixels,
        )
        request = ExpensePreviewJobRequest.model_validate(body.model_dump(exclude={"file_ids"}))
        digest = self._jobs.fingerprint(request, body.file_ids)
        existing = await self._jobs.find_existing(workspace_id, user_id, key, digest)
        if existing is not None:
            return existing
        context = await self._context.read(workspace_id, user_id, body.wallet_id, body.category_ids)
        data = ExpensePreviewJobInput(request=request, context=context, files=files)
        return await self._jobs.enqueue(workspace_id, user_id, key, digest, data)
