from pydantic import ConfigDict, Field

from ..baseschema import BaseSchema


class ValidatedFile(BaseSchema):
    """Загружаемый файл, прошедший проверку типа и размера."""

    model_config = ConfigDict(frozen=True)

    original_filename: str = Field(description="Исходное имя файла")
    stem: str = Field(description="Имя файла без расширения")
    extension: str = Field(description="Расширение файла")
    content_type: str = Field(description="MIME-тип файла")
    size_bytes: int = Field(description="Размер файла в байтах")
    image_width: int | None = Field(default=None, description="Ширина изображения в пикселях")
    image_height: int | None = Field(default=None, description="Высота изображения в пикселях")
    is_animated: bool | None = Field(default=None, description="Признак анимированного изображения")
