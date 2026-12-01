from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from api.schemas.fixed_rate import FixedRateListParams, FixedRateOut, FixedRateWrite
from core.protocols.fixed_rate import FixedRateFilters
from core.schemas import Page
from core.services.fixed_rate import FixedRateService
from depends.fixed_rate import get_fixed_rate_service
from depends.workspace import require_workspace

router = APIRouter(prefix="/api/workspaces/{workspace_id}/fixed-rates", tags=["Fixed rates"])


@router.get("", response_model=Page[FixedRateOut])
async def list_fixed_rates(
    params: Annotated[FixedRateListParams, Query()],
    workspace_id: Annotated[UUID, Depends(require_workspace)],
    service: Annotated[FixedRateService, Depends(get_fixed_rate_service)],
) -> Page[FixedRateOut]:
    items, total = await service.list(
        workspace_id,
        FixedRateFilters(
            wallet_id=params.wallet_id,
            source_currency_id=params.source_currency_id,
            target_currency_id=params.target_currency_id,
            date_from=params.date_from,
            date_to=params.date_to,
        ),
        limit=params.limit,
        offset=params.offset,
    )
    return Page[FixedRateOut](
        items=[FixedRateOut.model_validate(item) for item in items],
        total=total,
        limit=params.limit,
        offset=params.offset,
    )


@router.post("", response_model=FixedRateOut, status_code=status.HTTP_201_CREATED)
async def create_fixed_rate(
    body: FixedRateWrite,
    workspace_id: Annotated[UUID, Depends(require_workspace)],
    service: Annotated[FixedRateService, Depends(get_fixed_rate_service)],
) -> FixedRateOut:
    rate = await service.create(
        workspace_id,
        wallet_id=body.wallet_id,
        target_currency_id=body.target_currency_id,
        rate=body.rate,
        occurred_at=body.occurred_at,
    )
    return FixedRateOut.model_validate(rate)


@router.put("/{rate_id}", response_model=FixedRateOut)
async def update_fixed_rate(
    rate_id: UUID,
    body: FixedRateWrite,
    workspace_id: Annotated[UUID, Depends(require_workspace)],
    service: Annotated[FixedRateService, Depends(get_fixed_rate_service)],
) -> FixedRateOut:
    rate = await service.update(
        workspace_id,
        rate_id,
        wallet_id=body.wallet_id,
        target_currency_id=body.target_currency_id,
        rate=body.rate,
        occurred_at=body.occurred_at,
    )
    return FixedRateOut.model_validate(rate)


@router.delete("/{rate_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_fixed_rate(
    rate_id: UUID,
    workspace_id: Annotated[UUID, Depends(require_workspace)],
    service: Annotated[FixedRateService, Depends(get_fixed_rate_service)],
) -> None:
    await service.delete(workspace_id, rate_id)
