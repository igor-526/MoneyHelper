from fastapi import APIRouter

from depends.services import IconServiceDep

router = APIRouter(prefix="/api/icons", tags=["Icons"])


@router.get("", response_model=list[str])
async def list_icons(icon_service: IconServiceDep) -> list[str]:
    return await icon_service.list_icon_names()
