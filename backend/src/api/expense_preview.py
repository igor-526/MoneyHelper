from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Response

from api.schemas.expense_batch_create import ExpenseBatchCreated
from api.schemas.expense_preview import ExpensePreviewInput
from core.protocols.file import FileLookup
from core.schemas import Page, PageParams
from core.schemas.expense_preview_job import (
    ExpensePreviewConfirm,
    ExpensePreviewJobCreated,
    ExpensePreviewJobInput,
    ExpensePreviewJobRequest,
    ExpensePreviewJobState,
    ExpensePreviewOut,
)
from core.services.expense_preview_job import (
    ExpensePreviewConfirmationService,
    ExpensePreviewJobService,
    fingerprint,
    validate_preview_files,
)
from depends.auth import get_current_user
from depends.expense_preview import (
    ExpensePreviewContextLoader,
    ExpensePreviewLimits,
    get_expense_preview_confirmation_service,
    get_expense_preview_context_loader,
    get_expense_preview_job_service,
    get_expense_preview_limits,
    is_expense_preview_enabled,
    require_expense_preview_enabled,
)
from depends.file import get_file_reader
from depends.workspace import require_workspace

router = APIRouter(prefix="/api/workspaces/{workspace_id}/transactions/ai", tags=["Transactions"])
JobService = Annotated[ExpensePreviewJobService, Depends(get_expense_preview_job_service)]
UserId = Annotated[UUID, Depends(get_current_user)]


@router.get("/capability")
async def expense_preview_capability(
    workspace_id: Annotated[UUID, Depends(require_workspace)],
    enabled: Annotated[bool, Depends(is_expense_preview_enabled)],
) -> dict[str, bool]:
    return {"enabled": enabled}


@router.post("/preview", status_code=202, dependencies=[Depends(require_expense_preview_enabled)])
async def preview_expenses(
    workspace_id: Annotated[UUID, Depends(require_workspace)],
    body: ExpensePreviewInput,
    user_id: UserId,
    key: Annotated[UUID, Header(alias="Idempotency-Key")],
    jobs: JobService,
    files_reader: Annotated[FileLookup, Depends(get_file_reader)],
    load_context: Annotated[ExpensePreviewContextLoader, Depends(get_expense_preview_context_loader)],
    limits: Annotated[ExpensePreviewLimits, Depends(get_expense_preview_limits)],
) -> ExpensePreviewJobCreated:
    job_files = await validate_preview_files(
        files_reader,
        workspace_id,
        body.file_ids,
        max_image_bytes=limits.image_bytes,
        max_image_pixels=limits.image_pixels,
    )
    job_request = ExpensePreviewJobRequest.model_validate(body.model_dump(exclude={"file_ids"}))
    digest = fingerprint(job_request, body.file_ids)
    existing = await jobs.find_existing(workspace_id, user_id, key, digest)
    if existing is not None:
        return ExpensePreviewJobCreated(job_id=existing)
    context = await load_context(workspace_id, user_id, body.wallet_id, body.category_ids)
    job_id = await jobs.enqueue(
        workspace_id,
        user_id,
        key,
        digest,
        ExpensePreviewJobInput(request=job_request, context=context, files=job_files),
    )
    return ExpensePreviewJobCreated(job_id=job_id)


@router.get("/jobs")
async def expense_preview_list(
    workspace_id: Annotated[UUID, Depends(require_workspace)],
    params: Annotated[PageParams, Query()],
    response: Response,
    user_id: UserId,
    jobs: JobService,
) -> Page[ExpensePreviewJobState]:
    response.headers["Cache-Control"] = "no-store"
    items, total = await jobs.list_jobs(workspace_id, user_id, params.limit, params.offset)
    return Page[ExpensePreviewJobState](items=items, total=total, limit=params.limit, offset=params.offset)


@router.get("/jobs/{job_id}")
async def expense_preview_status(
    workspace_id: UUID, job_id: UUID, response: Response, user_id: UserId, jobs: JobService
) -> ExpensePreviewJobState:
    response.headers["Cache-Control"] = "no-store"
    return await jobs.read_state(workspace_id, user_id, job_id)


@router.get("/jobs/{job_id}/result")
async def expense_preview_result(
    workspace_id: UUID, job_id: UUID, response: Response, user_id: UserId, jobs: JobService
) -> ExpensePreviewOut:
    response.headers["Cache-Control"] = "no-store"
    return await jobs.read_result(workspace_id, user_id, job_id)


@router.delete("/jobs/{job_id}", status_code=204)
async def expense_preview_delete(workspace_id: UUID, job_id: UUID, user_id: UserId, jobs: JobService) -> None:
    await jobs.remove(workspace_id, user_id, job_id)


@router.post("/jobs/{job_id}/confirm", status_code=201)
async def expense_preview_confirm(
    workspace_id: UUID,
    job_id: UUID,
    body: ExpensePreviewConfirm,
    key: Annotated[UUID, Header(alias="Idempotency-Key")],
    user_id: UserId,
    service: Annotated[ExpensePreviewConfirmationService, Depends(get_expense_preview_confirmation_service)],
) -> ExpenseBatchCreated:
    return ExpenseBatchCreated(ids=await service.confirm(workspace_id, user_id, job_id, key, body))
