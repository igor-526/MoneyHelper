from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from core.schemas.api import Page, ProductDetailOut, ProductGroupRefOut, ProductListParams, ProductOut
from depends.auth import WorkspaceIdDep
from depends.services import ProductServiceDep

router = APIRouter(prefix="/api/workspaces/{workspace_id}/products", tags=["Products"])


@router.get("", response_model=Page[ProductOut])
async def list_products(
    params: Annotated[ProductListParams, Query()],
    workspace_id: WorkspaceIdDep,
    product_service: ProductServiceDep,
) -> Page[ProductOut]:
    items, total = await product_service.list_products(
        workspace_id,
        search=params.search,
        ungrouped=params.ungrouped,
        group_id=params.group_id,
        limit=params.limit,
        offset=params.offset,
    )
    return Page[ProductOut](
        items=[ProductOut.model_validate(item) for item in items],
        total=total,
        limit=params.limit,
        offset=params.offset,
    )


@router.get("/{product_id}", response_model=ProductDetailOut)
async def get_product(
    product_id: UUID,
    workspace_id: WorkspaceIdDep,
    product_service: ProductServiceDep,
) -> ProductDetailOut:
    product, groups = await product_service.get_product(product_id, workspace_id)
    return ProductDetailOut(
        **ProductOut.model_validate(product).model_dump(),
        groups=[ProductGroupRefOut.model_validate(group) for group in groups],
    )
