from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status
from starlette.datastructures import UploadFile

from api.schemas.file import FileAttachmentOut
from core.exceptions import ClientError, FileTooLargeError
from core.services.file import FileService
from depends.file import get_file_max_bytes, get_file_service
from depends.workspace import require_workspace

CHUNK_SIZE = 64 * 1024

router = APIRouter(prefix="/api/workspaces/{workspace_id}/files", tags=["Files"])


async def _read_upload_limited(upload: UploadFile, max_bytes: int) -> bytes:
    buffer = bytearray()
    try:
        if upload.size is not None and upload.size > max_bytes:
            raise FileTooLargeError("Превышен допустимый размер файла")
        while chunk := await upload.read(CHUNK_SIZE):
            if len(buffer) + len(chunk) > max_bytes:
                raise FileTooLargeError("Превышен допустимый размер файла")
            buffer.extend(chunk)
    finally:
        await upload.close()
    if not buffer:
        raise ClientError("Файл не может быть пустым")
    return bytes(buffer)


@router.post("", response_model=FileAttachmentOut, status_code=status.HTTP_201_CREATED)
async def upload_file(
    request: Request,
    workspace_id: Annotated[UUID, Depends(require_workspace)],
    file_service: Annotated[FileService, Depends(get_file_service)],
    max_bytes: Annotated[int, Depends(get_file_max_bytes)],
) -> FileAttachmentOut:
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "multipart/form-data":
        raise ClientError("Ожидается файл в формате multipart/form-data")
    await request.body()
    async with request.form(max_files=1, max_fields=0, max_part_size=max_bytes) as form:
        file = form.get("file")
        if len(form.multi_items()) != 1 or not isinstance(file, UploadFile):
            raise ClientError("Передайте один файл в поле file")
        data = await _read_upload_limited(file, max_bytes)
        attachment = await file_service.upload(
            workspace_id,
            original_filename=file.filename,
            data=data,
        )
    return FileAttachmentOut.model_validate(attachment)
