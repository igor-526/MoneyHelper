from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, Query, status

from core.schemas import TagFilter
from core.schemas.api import (
    ExpenseBatchCreated,
    ExpenseBatchCreateInput,
    OperationBatchDelete,
    OperationBatchMove,
    OperationBatchTags,
    Page,
    TransactionCreate,
    TransactionListParams,
    TransactionOut,
    TransactionUpdate,
)
from depends.auth import CurrentUserIdDep, WorkspaceIdDep
from depends.services import ExpenseBatchServiceDep, TransactionServiceDep

router = APIRouter(prefix="/api/workspaces/{workspace_id}/transactions", tags=["Transactions"])


@router.post("", response_model=TransactionOut, status_code=status.HTTP_201_CREATED)
async def create_transaction(
    body: TransactionCreate,
    workspace_id: WorkspaceIdDep,
    transaction_service: TransactionServiceDep,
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
        positions=body.positions,
    )
    return TransactionOut.model_validate(transaction)


@router.get("", response_model=Page[TransactionOut])
async def list_transactions(
    params: Annotated[TransactionListParams, Query()],
    workspace_id: WorkspaceIdDep,
    transaction_service: TransactionServiceDep,
) -> Page[TransactionOut]:
    items, total = await transaction_service.list_transactions(
        workspace_id,
        wallet_ids=params.wallet_ids,
        category_ids=params.category_ids,
        comment_query=params.comment_query,
        tag_filter=TagFilter.from_query(params.tags, params.untagged),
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
    user_id: CurrentUserIdDep,
    key: Annotated[UUID, Header(alias="Idempotency-Key")],
    service: ExpenseBatchServiceDep,
) -> ExpenseBatchCreated:
    return ExpenseBatchCreated(ids=await service.create(workspace_id, user_id, key, body))


@router.post("/bulk/delete", status_code=status.HTTP_204_NO_CONTENT)
async def bulk_delete_transactions(
    body: OperationBatchDelete,
    workspace_id: WorkspaceIdDep,
    service: TransactionServiceDep,
) -> None:
    await service.batch.delete(workspace_id, body.ids)


@router.post("/bulk/move", status_code=status.HTTP_204_NO_CONTENT)
async def bulk_move_transactions(
    body: OperationBatchMove,
    workspace_id: WorkspaceIdDep,
    service: TransactionServiceDep,
) -> None:
    await service.batch.move(workspace_id, body.ids, body.category_id)


@router.post("/bulk/tags", status_code=status.HTTP_204_NO_CONTENT)
async def bulk_add_transaction_tags(
    body: OperationBatchTags,
    workspace_id: WorkspaceIdDep,
    service: TransactionServiceDep,
) -> None:
    await service.batch.add_tags(workspace_id, body.ids, body.tags)


@router.get("/{transaction_id}", response_model=TransactionOut)
async def get_transaction(
    transaction_id: UUID,
    workspace_id: WorkspaceIdDep,
    transaction_service: TransactionServiceDep,
) -> TransactionOut:
    transaction = await transaction_service.get_transaction(transaction_id, workspace_id)
    return TransactionOut.model_validate(transaction)


@router.put("/{transaction_id}", response_model=TransactionOut)
async def update_transaction(
    transaction_id: UUID,
    body: TransactionUpdate,
    workspace_id: WorkspaceIdDep,
    transaction_service: TransactionServiceDep,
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
        positions=body.positions if "positions" in body.model_fields_set else None,
    )
    return TransactionOut.model_validate(transaction)


@router.delete("/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_transaction(
    transaction_id: UUID,
    workspace_id: WorkspaceIdDep,
    transaction_service: TransactionServiceDep,
) -> None:
    await transaction_service.delete_transaction(transaction_id, workspace_id)
