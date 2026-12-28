from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response, status

from core.schemas.api import (
    ForbiddenParentsOut,
    Page,
    ProductGroupCreate,
    ProductGroupDetailOut,
    ProductGroupLinksAdd,
    ProductGroupLinksDelete,
    ProductGroupListParams,
    ProductGroupOut,
    ProductGroupRefOut,
    ProductGroupRename,
    ProductOut,
)
from depends.auth import WorkspaceIdDep
from depends.services import ProductGroupServiceDep

router = APIRouter(prefix="/api/workspaces/{workspace_id}/product-groups", tags=["Product groups"])


@router.get("", response_model=Page[ProductGroupOut])
async def list_product_groups(
    params: Annotated[ProductGroupListParams, Query()],
    workspace_id: WorkspaceIdDep,
    group_service: ProductGroupServiceDep,
) -> Page[ProductGroupOut]:
    items, total = await group_service.list_groups(
        workspace_id,
        search=params.search,
        root=params.root,
        parent_id=params.parent_id,
        limit=params.limit,
        offset=params.offset,
    )
    return Page[ProductGroupOut](
        items=[ProductGroupOut.model_validate(item) for item in items],
        total=total,
        limit=params.limit,
        offset=params.offset,
    )


@router.post("", response_model=ProductGroupOut, status_code=status.HTTP_201_CREATED)
async def create_product_group(
    body: ProductGroupCreate,
    workspace_id: WorkspaceIdDep,
    group_service: ProductGroupServiceDep,
) -> ProductGroupOut:
    group = await group_service.create_group(workspace_id, name=body.name, parent_ids=body.parent_ids)
    return ProductGroupOut.model_validate(group)


@router.post("/links", status_code=status.HTTP_204_NO_CONTENT)
async def add_product_group_links(
    body: ProductGroupLinksAdd,
    workspace_id: WorkspaceIdDep,
    group_service: ProductGroupServiceDep,
) -> Response:
    await group_service.add_links(
        workspace_id, parent_ids=body.parent_ids, product_ids=body.product_ids, group_ids=body.group_ids
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/links/delete", status_code=status.HTTP_204_NO_CONTENT)
async def delete_product_group_links(
    body: ProductGroupLinksDelete,
    workspace_id: WorkspaceIdDep,
    group_service: ProductGroupServiceDep,
) -> Response:
    await group_service.remove_links(
        workspace_id, parent_id=body.parent_id, product_ids=body.product_ids, group_ids=body.group_ids
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{group_id}", response_model=ProductGroupDetailOut)
async def get_product_group(
    group_id: UUID,
    workspace_id: WorkspaceIdDep,
    group_service: ProductGroupServiceDep,
) -> ProductGroupDetailOut:
    group, parents, subgroups, products = await group_service.get_group_detail(group_id, workspace_id)
    return ProductGroupDetailOut(
        **ProductGroupOut.model_validate(group).model_dump(),
        parents=[ProductGroupRefOut.model_validate(item) for item in parents],
        groups=[ProductGroupOut.model_validate(item) for item in subgroups],
        products=[ProductOut.model_validate(item) for item in products],
    )


@router.patch("/{group_id}", response_model=ProductGroupOut)
async def rename_product_group(
    group_id: UUID,
    body: ProductGroupRename,
    workspace_id: WorkspaceIdDep,
    group_service: ProductGroupServiceDep,
) -> ProductGroupOut:
    group = await group_service.rename_group(group_id, workspace_id, body.name)
    return ProductGroupOut.model_validate(group)


@router.delete("/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_product_group(
    group_id: UUID,
    workspace_id: WorkspaceIdDep,
    group_service: ProductGroupServiceDep,
) -> Response:
    await group_service.delete_group(group_id, workspace_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{group_id}/forbidden-parents", response_model=ForbiddenParentsOut)
async def get_forbidden_parents(
    group_id: UUID,
    workspace_id: WorkspaceIdDep,
    group_service: ProductGroupServiceDep,
) -> ForbiddenParentsOut:
    ids = await group_service.forbidden_parents(group_id, workspace_id)
    return ForbiddenParentsOut(ids=ids)
