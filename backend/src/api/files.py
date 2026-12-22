from fastapi import APIRouter, Request, status
from starlette.datastructures import UploadFile

from core.exceptions import ClientError, FileTooLargeError
from core.schemas.api import FileAttachmentOut
from depends.auth import WorkspaceIdDep
from depends.services import FileServiceDep
from depends.utils import FileMaxBytesDep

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
    workspace_id: WorkspaceIdDep,
    file_service: FileServiceDep,
    max_bytes: FileMaxBytesDep,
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
