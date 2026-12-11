from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from api.schemas.tag import TagListParams, TagsOut
from core.services.tag import TagService
from depends.tag import get_tag_service
from depends.workspace import require_workspace

router = APIRouter(prefix="/api/workspaces/{workspace_id}/tags", tags=["Tags"])


@router.get("", response_model=TagsOut)
async def list_tags(
    params: Annotated[TagListParams, Query()],
    workspace_id: Annotated[UUID, Depends(require_workspace)],
    tag_service: Annotated[TagService, Depends(get_tag_service)],
) -> TagsOut:
    items = await tag_service.list_tags(workspace_id, type=params.type)
    return TagsOut(items=items)
