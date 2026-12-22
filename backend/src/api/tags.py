from typing import Annotated

from fastapi import APIRouter, Query

from core.schemas.api import TagListParams, TagsOut
from depends.auth import WorkspaceIdDep
from depends.services import TagServiceDep

router = APIRouter(prefix="/api/workspaces/{workspace_id}/tags", tags=["Tags"])


@router.get("", response_model=TagsOut)
async def list_tags(
    params: Annotated[TagListParams, Query()],
    workspace_id: WorkspaceIdDep,
    tag_service: TagServiceDep,
) -> TagsOut:
    items = await tag_service.list_tags(workspace_id, type=params.type)
    return TagsOut(items=items)
