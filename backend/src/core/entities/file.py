from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from core.entities.base import Entity

IMAGE_CONTENT_TYPES: frozenset[str] = frozenset(
    {
        "image/jpeg",
        "image/png",
        "image/webp",
        "image/gif",
        "image/bmp",
        "image/avif",
    }
)

AI_PREVIEW_IMAGE_CONTENT_TYPES: frozenset[str] = frozenset(
    {
        "image/jpeg",
        "image/png",
        "image/webp",
    }
)


class FileAttachment(BaseModel):
    id: UUID
    filename: str
    content_type: str
    size_bytes: int
    url: str
    is_image: bool


class StoredFile(Entity):
    workspace_id: UUID | None
    original_filename: str
    stored_filename: str
    storage_key: str
    content_type: str
    size_bytes: int
    image_width: int | None = None
    image_height: int | None = None
    is_animated: bool | None = None
    created_at: datetime

    @property
    def is_image(self) -> bool:
        return self.content_type in IMAGE_CONTENT_TYPES

    def to_attachment(self, url: str) -> FileAttachment:
        return FileAttachment(
            id=self.id,
            filename=self.stored_filename,
            content_type=self.content_type,
            size_bytes=self.size_bytes,
            url=url,
            is_image=self.is_image,
        )
