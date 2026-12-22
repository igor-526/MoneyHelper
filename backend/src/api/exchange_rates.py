from uuid import UUID

from fastapi import APIRouter

from core.schemas.api import WorkspaceExchangeRatesOut
from depends.auth import CurrentUserIdDep
from depends.services import ExchangeRateServiceDep

router = APIRouter(prefix="/api/workspaces/{workspace_id}/exchange-rates", tags=["Exchange rates"])


@router.get("", response_model=WorkspaceExchangeRatesOut)
async def get_exchange_rates(
    workspace_id: UUID,
    user_id: CurrentUserIdDep,
    service: ExchangeRateServiceDep,
) -> WorkspaceExchangeRatesOut:
    return WorkspaceExchangeRatesOut.model_validate(await service.get_rates(workspace_id, user_id))
