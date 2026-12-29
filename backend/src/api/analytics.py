from typing import Annotated

from fastapi import APIRouter, Query

from core.schemas import TagFilter
from core.schemas.api import (
    AnalyticsBucketOut,
    AnalyticsOut,
    AnalyticsQueryParams,
    ExchangeRateHistoryOut,
    ExchangeRateHistoryQueryParams,
    ExchangeRatePointOut,
    PositionAnalyticsOut,
    PositionAnalyticsQueryParams,
)
from depends.auth import WorkspaceIdDep
from depends.services import AnalyticsServiceDep, ExchangeRateHistoryServiceDep, PositionAnalyticsServiceDep

router = APIRouter(prefix="/api/workspaces/{workspace_id}/analytics", tags=["Analytics"])


@router.get("/rates", response_model=ExchangeRateHistoryOut)
async def get_exchange_rate_history(
    params: Annotated[ExchangeRateHistoryQueryParams, Query()],
    workspace_id: WorkspaceIdDep,
    service: ExchangeRateHistoryServiceDep,
) -> ExchangeRateHistoryOut:
    history = await service.get_history(
        workspace_id,
        base_currency_id=params.currency_id,
        quote_currency_id=params.quote_currency_id,
        date_from=params.date_from,
        date_to=params.date_to,
        include_excluded=params.include_excluded,
        wallet_id=params.wallet_id,
        tag_filter=TagFilter.from_query(params.tags, params.untagged),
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


@router.get("/positions", response_model=PositionAnalyticsOut)
async def get_position_analytics(
    params: Annotated[PositionAnalyticsQueryParams, Query()],
    workspace_id: WorkspaceIdDep,
    service: PositionAnalyticsServiceDep,
) -> PositionAnalyticsOut:
    return await service.get_positions(
        workspace_id,
        product_ids=params.product_ids,
        group_ids=params.group_ids,
        mode=params.mode,
        unit_kind=params.unit_kind,
        display_currency_id=params.display_currency,
        date_from=params.date_from,
        date_to=params.date_to,
        include_excluded=params.include_excluded,
        wallet_ids=params.wallet_ids,
        category_ids=params.category_ids,
        tag_filter=TagFilter.from_query(params.tags, params.untagged),
    )


@router.get("", response_model=AnalyticsOut)
async def get_analytics(
    params: Annotated[AnalyticsQueryParams, Query()],
    workspace_id: WorkspaceIdDep,
    analytics_service: AnalyticsServiceDep,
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
        tag_filter=TagFilter.from_query(params.tags, params.untagged),
    )
    return AnalyticsOut(
        display_currency_id=display_currency_id,
        buckets=[
            AnalyticsBucketOut(group_key=key, income=income, expense=expense) for key, income, expense in buckets
        ],
        unconverted_currencies=unconverted,
    )
