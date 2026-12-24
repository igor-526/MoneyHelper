from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, status

from core.schemas.api import CategoryCreate, CategoryListParams, CategoryOut, CategoryUpdate, Page
from depends.auth import WorkspaceIdDep
from depends.services import CategoryServiceDep

router = APIRouter(prefix="/api/workspaces/{workspace_id}/categories", tags=["Categories"])


@router.post("", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
async def create_category(
    body: CategoryCreate,
    workspace_id: WorkspaceIdDep,
    category_service: CategoryServiceDep,
) -> CategoryOut:
    category = await category_service.create_category(
        workspace_id,
        type=body.type,
        name=body.name,
        icon=body.icon,
        parent_id=body.parent_id,
        ai_description=body.ai_description,
    )
    return CategoryOut.model_validate(category)


@router.get("", response_model=Page[CategoryOut])
async def list_categories(
    params: Annotated[CategoryListParams, Query()],
    workspace_id: WorkspaceIdDep,
    category_service: CategoryServiceDep,
) -> Page[CategoryOut]:
    items, total = await category_service.list_categories(
        workspace_id, type=params.type, limit=params.limit, offset=params.offset
    )
    return Page[CategoryOut](
        items=[CategoryOut.model_validate(item) for item in items],
        total=total,
        limit=params.limit,
        offset=params.offset,
    )


@router.get("/{category_id}", response_model=CategoryOut)
async def get_category(
    category_id: UUID,
    workspace_id: WorkspaceIdDep,
    category_service: CategoryServiceDep,
) -> CategoryOut:
    category = await category_service.get_category(category_id, workspace_id)
    return CategoryOut.model_validate(category)


@router.put("/{category_id}", response_model=CategoryOut)
async def update_category(
    category_id: UUID,
    body: CategoryUpdate,
    workspace_id: WorkspaceIdDep,
    category_service: CategoryServiceDep,
) -> CategoryOut:
    category = await category_service.update_category(
        category_id,
        workspace_id,
        type=body.type,
        name=body.name,
        icon=body.icon,
        parent_id=body.parent_id,
        ai_description=body.ai_description,
    )
    return CategoryOut.model_validate(category)


@router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_category(
    category_id: UUID,
    workspace_id: WorkspaceIdDep,
    category_service: CategoryServiceDep,
) -> None:
    await category_service.delete_category(category_id, workspace_id)
