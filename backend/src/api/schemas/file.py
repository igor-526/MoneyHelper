from uuid import UUID

from core.schemas.base import Schema


class FileAttachmentOut(Schema):
    id: UUID
    filename: str
    content_type: str
    size_bytes: int
    url: str
    is_image: bool
