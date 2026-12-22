from typing import Annotated

from fastapi import APIRouter, Query

from core.schemas.api import CurrencyOut, Page, PageParams
from depends.services import CurrencyServiceDep

router = APIRouter(prefix="/api/currencies", tags=["Currencies"])


@router.get("", response_model=Page[CurrencyOut])
async def list_currencies(
    params: Annotated[PageParams, Query()],
    currency_service: CurrencyServiceDep,
) -> Page[CurrencyOut]:
    items, total = await currency_service.list_currencies(limit=params.limit, offset=params.offset)
    return Page[CurrencyOut](
        items=[CurrencyOut.model_validate(item) for item in items],
        total=total,
        limit=params.limit,
        offset=params.offset,
    )
