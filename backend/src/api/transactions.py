from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, status

from api.schemas.expense_batch_create import ExpenseBatchCreated, ExpenseBatchCreateInput
from api.schemas.operation_batch import OperationBatchDelete, OperationBatchMove, OperationBatchTags
from api.schemas.tag_filter import build_tag_filter
from api.schemas.transaction import (
    TransactionCreate,
    TransactionListParams,
    TransactionOut,
    TransactionUpdate,
)
from core.schemas import Page
from core.services.expense_batch_create import ExpenseBatchService
from core.services.transaction import TransactionService
from depends.auth import get_current_user
from depends.expense_batch_create import get_expense_batch_service
from depends.transaction import get_transaction_service
from depends.workspace import require_workspace

router = APIRouter(prefix="/api/workspaces/{workspace_id}/transactions", tags=["Transactions"])


@router.post("", response_model=TransactionOut, status_code=status.HTTP_201_CREATED)
async def create_transaction(
    body: TransactionCreate,
    workspace_id: Annotated[UUID, Depends(require_workspace)],
    transaction_service: Annotated[TransactionService, Depends(get_transaction_service)],
) -> TransactionOut:
    transaction = await transaction_service.create_transaction(
        workspace_id,
        wallet_id=body.wallet_id,
        category_id=body.category_id,
        amount=body.amount,
        auto_topup_amount=body.auto_topup_amount,
        occurred_at=body.occurred_at,
        comment=body.comment,
        tags=body.tags,
        exclude_from_analytics=body.exclude_from_analytics,
        file_ids=body.file_ids,
    )
    return TransactionOut.model_validate(transaction)


@router.get("", response_model=Page[TransactionOut])
async def list_transactions(
    params: Annotated[TransactionListParams, Query()],
    workspace_id: Annotated[UUID, Depends(require_workspace)],
    transaction_service: Annotated[TransactionService, Depends(get_transaction_service)],
) -> Page[TransactionOut]:
    items, total = await transaction_service.list_transactions(
        workspace_id,
        wallet_ids=params.wallet_ids,
        category_ids=params.category_ids,
        comment_query=params.comment_query,
        tag_filter=build_tag_filter(params.tags, params.untagged),
        wallet_id=params.wallet_id,
        category_id=params.category_id,
        date_from=params.date_from,
        date_to=params.date_to,
        limit=params.limit,
        offset=params.offset,
    )
    return Page[TransactionOut](
        items=[TransactionOut.model_validate(item) for item in items],
        total=total,
        limit=params.limit,
        offset=params.offset,
    )


@router.post("/batch-create", response_model=ExpenseBatchCreated, status_code=status.HTTP_201_CREATED)
async def create_expense_batch(
    body: ExpenseBatchCreateInput,
    workspace_id: UUID,
    user_id: Annotated[UUID, Depends(get_current_user)],
    key: Annotated[UUID, Header(alias="Idempotency-Key")],
    service: Annotated[ExpenseBatchService, Depends(get_expense_batch_service, scope="function")],
) -> ExpenseBatchCreated:
    return ExpenseBatchCreated(ids=await service.create(workspace_id, user_id, key, body))


@router.post("/bulk/delete", status_code=status.HTTP_204_NO_CONTENT)
async def bulk_delete_transactions(
    body: OperationBatchDelete,
    workspace_id: Annotated[UUID, Depends(require_workspace)],
    service: Annotated[TransactionService, Depends(get_transaction_service)],
) -> None:
    await service.batch.delete(workspace_id, body.ids)


@router.post("/bulk/move", status_code=status.HTTP_204_NO_CONTENT)
async def bulk_move_transactions(
    body: OperationBatchMove,
    workspace_id: Annotated[UUID, Depends(require_workspace)],
    service: Annotated[TransactionService, Depends(get_transaction_service)],
) -> None:
    await service.batch.move(workspace_id, body.ids, body.category_id)


@router.post("/bulk/tags", status_code=status.HTTP_204_NO_CONTENT)
async def bulk_add_transaction_tags(
    body: OperationBatchTags,
    workspace_id: Annotated[UUID, Depends(require_workspace)],
    service: Annotated[TransactionService, Depends(get_transaction_service)],
) -> None:
    await service.batch.add_tags(workspace_id, body.ids, body.tags)


@router.get("/{transaction_id}", response_model=TransactionOut)
async def get_transaction(
    transaction_id: UUID,
    workspace_id: Annotated[UUID, Depends(require_workspace)],
    transaction_service: Annotated[TransactionService, Depends(get_transaction_service)],
) -> TransactionOut:
    transaction = await transaction_service.get_transaction(transaction_id, workspace_id)
    return TransactionOut.model_validate(transaction)


@router.put("/{transaction_id}", response_model=TransactionOut)
async def update_transaction(
    transaction_id: UUID,
    body: TransactionUpdate,
    workspace_id: Annotated[UUID, Depends(require_workspace)],
    transaction_service: Annotated[TransactionService, Depends(get_transaction_service)],
) -> TransactionOut:
    transaction = await transaction_service.update_transaction(
        transaction_id,
        workspace_id,
        wallet_id=body.wallet_id,
        category_id=body.category_id,
        amount=body.amount,
        auto_topup_amount=body.auto_topup_amount,
        occurred_at=body.occurred_at,
        comment=body.comment,
        tags=body.tags,
        exclude_from_analytics=body.exclude_from_analytics,
        file_ids=body.file_ids,
    )
    return TransactionOut.model_validate(transaction)


@router.delete("/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_transaction(
    transaction_id: UUID,
    workspace_id: Annotated[UUID, Depends(require_workspace)],
    transaction_service: Annotated[TransactionService, Depends(get_transaction_service)],
) -> None:
    await transaction_service.delete_transaction(transaction_id, workspace_id)
