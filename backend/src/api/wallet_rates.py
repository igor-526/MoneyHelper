from uuid import UUID

from fastapi import APIRouter

from core.schemas.api import WalletRateOut
from depends.auth import WorkspaceIdDep
from depends.services import WalletRateServiceDep

wallet_rates_router = APIRouter(tags=["Wallets"])


@wallet_rates_router.get("/api/workspaces/{workspace_id}/wallets/{wallet_id}/rates", response_model=WalletRateOut)
async def get_wallet_rate(
    wallet_id: UUID,
    workspace_id: WorkspaceIdDep,
    wallet_rate_service: WalletRateServiceDep,
) -> WalletRateOut:
    return WalletRateOut.model_validate(await wallet_rate_service.get_wallet_rate(wallet_id, workspace_id))
