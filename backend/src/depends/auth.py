from typing import Annotated
from uuid import UUID

from fastapi import Cookie, Depends

from core.exceptions import AuthenticationError, NotFoundError
from depends.repositories import WorkspaceRepositoryDep
from depends.utils import TokenServiceDep
from utils.session_cookies import ACCESS_COOKIE_NAME

WORKSPACE_NOT_FOUND_MESSAGE = "Воркспейс не найден"


def get_current_user(
    verifier: TokenServiceDep,
    access_token: Annotated[str | None, Cookie(alias=ACCESS_COOKIE_NAME)] = None,
) -> UUID:
    """Access проверяется без обращения к БД. Возвращает user_id — сервисы получают его явным аргументом."""
    if access_token is None:
        raise AuthenticationError("Требуется вход")
    return verifier.verify_access(access_token).user_id


CurrentUserIdDep = Annotated[UUID, Depends(get_current_user)]


async def require_workspace(workspace_id: UUID, user_id: CurrentUserIdDep, workspaces: WorkspaceRepositoryDep) -> UUID:
    """Проверяет, что `workspace_id` из пути принадлежит текущему пользователю, и возвращает его.

    Используется вместо `get_current_user` во всех роутерах, вложенных под `/api/workspaces/{workspace_id}`.
    """
    workspace = await workspaces.get_by_id(workspace_id, user_id)
    if workspace is None:
        raise NotFoundError(WORKSPACE_NOT_FOUND_MESSAGE)
    return workspace_id


WorkspaceIdDep = Annotated[UUID, Depends(require_workspace)]
