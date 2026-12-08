from base64 import b64encode
from io import BytesIO
from math import sqrt

from PIL import Image, ImageOps

from core.exceptions import ClientError
from core.protocols.expense_recognizer import RecognitionImage

_MAX_WORKING_PIXELS = 12_000_000
_MAX_WORKING_SIDE = 8000


def _resize_source(image: Image.Image) -> None:
    width, height = image.size
    pixels = width * height
    factor = min(1.0, _MAX_WORKING_SIDE / max(width, height), sqrt(_MAX_WORKING_PIXELS / pixels))
    dimensions = (max(1, int(width * factor)), max(1, int(height * factor)))
    if image.format == "JPEG":
        image.draft("RGB", dimensions)
    resampling = Image.Resampling.LANCZOS
    if pixels > _MAX_WORKING_PIXELS and image.mode in {"RGBA", "LA"}:
        # В Pillow обычный ресайз с альфа-каналом создаёт копию полного исходника.
        resampling = Image.Resampling.NEAREST
    image.thumbnail(dimensions, resampling, reducing_gap=None)
    ImageOps.exif_transpose(image, in_place=True)


def _flatten(image: Image.Image) -> Image.Image:
    if image.mode == "RGB":
        return image
    if image.mode in {"RGBA", "LA", "PA"} or "transparency" in image.info:
        with image.convert("RGBA") as rgba:
            background = Image.new("RGB", rgba.size, "white")
            background.paste(rgba, mask=rgba.getchannel("A"))
        return background
    return image.convert("RGB")


def image_data_url(source: RecognitionImage, byte_limit: int) -> str:
    try:
        with Image.open(BytesIO(source.data)) as original:
            _resize_source(original)
            image = _flatten(original)
            if image is not original:
                original.close()
            try:
                while True:
                    with BytesIO() as output:
                        image.save(output, format="JPEG", quality=85, optimize=True)
                        if output.tell() <= byte_limit:
                            return f"data:image/jpeg;base64,{b64encode(output.getbuffer()).decode('ascii')}"
                    width, height = image.size
                    dimensions = max(1, width * 4 // 5), max(1, height * 4 // 5)
                    if dimensions == image.size:
                        raise ClientError("Не удалось подготовить изображение для распознавания")
                    reduced = image.resize(dimensions, Image.Resampling.LANCZOS)
                    image.close()
                    image = reduced
            finally:
                image.close()
    except OSError, SyntaxError, ValueError, Image.DecompressionBombError:
        raise ClientError("Не удалось подготовить изображение для распознавания") from None
