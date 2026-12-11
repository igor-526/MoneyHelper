from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from api.schemas.analytics import (
    AnalyticsBucketOut,
    AnalyticsOut,
    AnalyticsQueryParams,
    ExchangeRateHistoryOut,
    ExchangeRateHistoryQueryParams,
    ExchangeRatePointOut,
)
from api.schemas.tag_filter import build_tag_filter
from core.services.analytics import AnalyticsService
from core.services.exchange_rate_history import ExchangeRateHistoryService
from depends.analytics import get_analytics_service, get_exchange_rate_history_service
from depends.workspace import require_workspace

router = APIRouter(prefix="/api/workspaces/{workspace_id}/analytics", tags=["Analytics"])


@router.get("/rates", response_model=ExchangeRateHistoryOut)
async def get_exchange_rate_history(
    params: Annotated[ExchangeRateHistoryQueryParams, Query()],
    workspace_id: Annotated[UUID, Depends(require_workspace)],
    service: Annotated[ExchangeRateHistoryService, Depends(get_exchange_rate_history_service)],
) -> ExchangeRateHistoryOut:
    history = await service.get_history(
        workspace_id,
        base_currency_id=params.currency_id,
        quote_currency_id=params.quote_currency_id,
        date_from=params.date_from,
        date_to=params.date_to,
        include_excluded=params.include_excluded,
        wallet_id=params.wallet_id,
        tag_filter=build_tag_filter(params.tags, params.untagged),
    )
    return ExchangeRateHistoryOut(
        base_currency_id=history.base_currency_id,
        quote_currency_id=history.quote_currency_id,
        points=[ExchangeRatePointOut(date=point.date, rate=point.rate) for point in history.points],
        wallet_points={
            wallet_id: [ExchangeRatePointOut(date=point.date, rate=point.rate) for point in points]
            for wallet_id, points in history.wallet_points.items()
        },
    )


@router.get("", response_model=AnalyticsOut)
async def get_analytics(
    params: Annotated[AnalyticsQueryParams, Query()],
    workspace_id: Annotated[UUID, Depends(require_workspace)],
    analytics_service: Annotated[AnalyticsService, Depends(get_analytics_service)],
) -> AnalyticsOut:
    display_currency_id, buckets, unconverted = await analytics_service.get_analytics(
        workspace_id,
        display_currency_id=params.display_currency,
        date_from=params.date_from,
        date_to=params.date_to,
        include_excluded=params.include_excluded,
        group_by=params.group_by,
        wallet_id=params.wallet_id,
        category_id=params.category_id,
        wallet_ids=params.wallet_ids,
        category_ids=params.category_ids,
        currency_id=params.currency_id,
        type=params.type,
        tag_filter=build_tag_filter(params.tags, params.untagged),
    )
    return AnalyticsOut(
        display_currency_id=display_currency_id,
        buckets=[
            AnalyticsBucketOut(group_key=key, income=income, expense=expense) for key, income, expense in buckets
        ],
        unconverted_currencies=unconverted,
    )
