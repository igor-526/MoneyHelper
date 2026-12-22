from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from .base import Entity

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
    """Файл, прикреплённый к операции, со ссылкой для скачивания."""

    id: UUID = Field(description="Идентификатор файла")
    filename: str = Field(description="Имя файла в хранилище")
    content_type: str = Field(description="MIME-тип файла")
    size_bytes: int = Field(description="Размер файла в байтах")
    url: str = Field(description="Публичная ссылка на файл")
    is_image: bool = Field(description="Признак того, что файл является изображением")


class StoredFile(Entity):
    """Файл, загруженный в хранилище S3."""

    workspace_id: UUID | None = Field(description="Идентификатор воркспейса-владельца")
    original_filename: str = Field(description="Исходное имя файла при загрузке")
    stored_filename: str = Field(description="Имя файла в хранилище")
    storage_key: str = Field(description="Ключ объекта в S3")
    content_type: str = Field(description="MIME-тип файла")
    size_bytes: int = Field(description="Размер файла в байтах")
    image_width: int | None = Field(default=None, description="Ширина изображения в пикселях")
    image_height: int | None = Field(default=None, description="Высота изображения в пикселях")
    is_animated: bool | None = Field(default=None, description="Признак анимированного изображения")
    created_at: datetime = Field(description="Момент загрузки (UTC)")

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
