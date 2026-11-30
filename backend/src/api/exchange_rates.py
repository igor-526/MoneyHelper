from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from api.schemas.exchange_rate import WorkspaceExchangeRatesOut
from core.services.exchange_rate import ExchangeRateService
from depends.auth import get_current_user
from depends.exchange_rate import get_exchange_rate_service

router = APIRouter(prefix="/api/workspaces/{workspace_id}/exchange-rates", tags=["Exchange rates"])


@router.get("", response_model=WorkspaceExchangeRatesOut)
async def get_exchange_rates(
    workspace_id: UUID,
    user_id: Annotated[UUID, Depends(get_current_user)],
    service: Annotated[ExchangeRateService, Depends(get_exchange_rate_service)],
) -> WorkspaceExchangeRatesOut:
    return WorkspaceExchangeRatesOut.model_validate(await service.get_rates(workspace_id, user_id))
