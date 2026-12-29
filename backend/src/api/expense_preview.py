from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Response

from core.exceptions import NotFoundError
from core.schemas.api import (
    ExpenseBatchCreated,
    ExpensePreviewConfirm,
    ExpensePreviewInput,
    ExpensePreviewJobCreated,
    ExpensePreviewJobState,
    ExpensePreviewOut,
    ExpensePreviewRefine,
    Page,
    PageParams,
    ReceiptQRCapability,
    ReceiptQRInput,
    ReceiptQRPreviewInput,
    ReceiptQRValidated,
)
from depends.auth import CurrentUserIdDep, WorkspaceIdDep
from depends.services import (
    ExpensePreviewConfirmationServiceDep,
    ExpensePreviewJobServiceDep,
    ExpensePreviewSubmissionServiceDep,
)
from depends.utils import (
    ExpensePreviewEnabledDep,
    LLMEnabledDep,
    QREnabledDep,
    require_expense_preview_enabled,
)

router = APIRouter(prefix="/api/workspaces/{workspace_id}/transactions/ai", tags=["Transactions"])


@router.get("/capability")
async def expense_preview_capability(
    workspace_id: WorkspaceIdDep,
    enabled: ExpensePreviewEnabledDep,
    qr_enabled: QREnabledDep,
) -> ReceiptQRCapability:
    return ReceiptQRCapability(enabled=enabled, qr_enabled=qr_enabled)


@router.post("/qr/validate")
async def validate_receipt_qr(
    workspace_id: WorkspaceIdDep, body: ReceiptQRInput, service: ExpensePreviewSubmissionServiceDep
) -> ReceiptQRValidated:
    return service.validate_qr(body.qrraw)


@router.post("/qr/preview", status_code=202)
async def preview_receipt_qr(
    workspace_id: WorkspaceIdDep,
    body: ReceiptQRPreviewInput,
    qr_enabled: QREnabledDep,
    user_id: CurrentUserIdDep,
    key: Annotated[UUID, Header(alias="Idempotency-Key")],
    service: ExpensePreviewSubmissionServiceDep,
) -> ExpensePreviewJobCreated:
    if not qr_enabled:
        raise NotFoundError("Импорт по QR отключён")
    return ExpensePreviewJobCreated(job_id=await service.submit_qr(workspace_id, user_id, key, body))


@router.post("/jobs/{job_id}/retry", status_code=202)
async def retry_receipt_qr(
    workspace_id: UUID,
    job_id: UUID,
    user_id: CurrentUserIdDep,
    jobs: ExpensePreviewJobServiceDep,
    qr_enabled: QREnabledDep,
    llm_enabled: LLMEnabledDep,
) -> ExpensePreviewJobCreated:
    await jobs.retry(workspace_id, user_id, job_id, qr_enabled=qr_enabled, llm_enabled=llm_enabled)
    return ExpensePreviewJobCreated(job_id=job_id)


@router.post("/preview", status_code=202, dependencies=[Depends(require_expense_preview_enabled)])
async def preview_expenses(
    workspace_id: WorkspaceIdDep,
    body: ExpensePreviewInput,
    user_id: CurrentUserIdDep,
    key: Annotated[UUID, Header(alias="Idempotency-Key")],
    service: ExpensePreviewSubmissionServiceDep,
) -> ExpensePreviewJobCreated:
    job_id = await service.submit(workspace_id, user_id, key, body)
    return ExpensePreviewJobCreated(job_id=job_id)


@router.get("/jobs")
async def expense_preview_list(
    workspace_id: WorkspaceIdDep,
    params: Annotated[PageParams, Query()],
    response: Response,
    user_id: CurrentUserIdDep,
    jobs: ExpensePreviewJobServiceDep,
) -> Page[ExpensePreviewJobState]:
    response.headers["Cache-Control"] = "no-store"
    items, total = await jobs.list_jobs(workspace_id, user_id, params.limit, params.offset)
    return Page[ExpensePreviewJobState](items=items, total=total, limit=params.limit, offset=params.offset)


@router.get("/jobs/{job_id}")
async def expense_preview_status(
    workspace_id: UUID, job_id: UUID, response: Response, user_id: CurrentUserIdDep, jobs: ExpensePreviewJobServiceDep
) -> ExpensePreviewJobState:
    response.headers["Cache-Control"] = "no-store"
    return await jobs.read_state(workspace_id, user_id, job_id)


@router.get("/jobs/{job_id}/result")
async def expense_preview_result(
    workspace_id: UUID, job_id: UUID, response: Response, user_id: CurrentUserIdDep, jobs: ExpensePreviewJobServiceDep
) -> ExpensePreviewOut:
    response.headers["Cache-Control"] = "no-store"
    return await jobs.read_result(workspace_id, user_id, job_id)


@router.post("/jobs/{job_id}/refine", status_code=202)
async def expense_preview_refine(
    workspace_id: UUID,
    job_id: UUID,
    body: ExpensePreviewRefine,
    enabled: ExpensePreviewEnabledDep,
    llm_enabled: LLMEnabledDep,
    user_id: CurrentUserIdDep,
    jobs: ExpensePreviewJobServiceDep,
) -> ExpensePreviewJobCreated:
    await jobs.refine(workspace_id, user_id, job_id, body.comment, photo_enabled=enabled, llm_enabled=llm_enabled)
    return ExpensePreviewJobCreated(job_id=job_id)


@router.delete("/jobs/{job_id}", status_code=204)
async def expense_preview_delete(
    workspace_id: UUID, job_id: UUID, user_id: CurrentUserIdDep, jobs: ExpensePreviewJobServiceDep
) -> None:
    await jobs.remove(workspace_id, user_id, job_id)


@router.post("/jobs/{job_id}/confirm", status_code=201)
async def expense_preview_confirm(
    workspace_id: UUID,
    job_id: UUID,
    body: ExpensePreviewConfirm,
    key: Annotated[UUID, Header(alias="Idempotency-Key")],
    user_id: CurrentUserIdDep,
    service: ExpensePreviewConfirmationServiceDep,
) -> ExpenseBatchCreated:
    return ExpenseBatchCreated(ids=await service.confirm(workspace_id, user_id, job_id, key, body))
