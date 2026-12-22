from uuid import UUID

from pydantic import Field

from ..baseschema import BaseSchema


class FileAttachmentOut(BaseSchema):
    """Файл, прикреплённый к операции."""

    id: UUID = Field(description="Идентификатор файла")
    filename: str = Field(description="Исходное имя файла")
    content_type: str = Field(description="MIME-тип содержимого файла")
    size_bytes: int = Field(description="Размер файла в байтах")
    url: str = Field(description="Ссылка для скачивания файла из хранилища")
    is_image: bool = Field(description="Признак того, что файл является изображением")
