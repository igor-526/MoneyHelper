from base64 import b64decode
from binascii import Error
from io import BytesIO

from PIL import Image, UnidentifiedImageError
from pydantic import ValidationError
from starlette.requests import ClientDisconnect, Request

from api.schemas.expense_preview import ExpensePreviewInput
from core.exceptions import ClientError
from core.exceptions.expense_preview import ExpensePreviewTooLargeError
from core.protocols.expense_recognizer import RecognitionImage

_FORMATS = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}


async def read_preview_body(request: Request, max_bytes: int) -> bytearray:
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
        raise ClientError("Тело запроса должно быть в формате JSON")
    raw_length = request.headers.get("content-length", "")
    if raw_length.isascii() and raw_length.isdecimal() and len(raw_length) < 20 and int(raw_length) > max_bytes:
        raise ExpensePreviewTooLargeError("Превышен размер запроса распознавания")
    body = bytearray()
    try:
        async for chunk in request.stream():
            if len(body) + len(chunk) > max_bytes:
                raise ExpensePreviewTooLargeError("Превышен размер запроса распознавания")
            body.extend(chunk)
    except ClientDisconnect:
        raise ClientError("Загрузка изображений прервана") from None
    return body


def parse_preview_body(body: bytearray) -> ExpensePreviewInput:
    try:
        return ExpensePreviewInput.model_validate_json(body)
    except ValidationError:
        raise ClientError("Проверьте кошелёк, категории, суммы и от одного до трёх изображений") from None


def prepare_images(images: list[str], max_bytes: int, max_pixels: int) -> tuple[RecognitionImage, ...]:
    return tuple(_decode_image(encoded, max_bytes, max_pixels) for encoded in images)


def _decode_image(encoded: str, max_bytes: int, max_pixels: int) -> RecognitionImage:
    if len(encoded) > (max_bytes + 2) // 3 * 4:
        raise ExpensePreviewTooLargeError("Превышен размер изображения")
    try:
        data = b64decode(encoded, validate=True)
    except Error, ValueError:
        raise ClientError("Изображение должно быть в формате base64") from None
    if len(data) > max_bytes:
        raise ExpensePreviewTooLargeError("Превышен размер изображения")
    try:
        with Image.open(BytesIO(data), formats=list(_FORMATS)) as image:
            if image.width * image.height > max_pixels:
                raise ExpensePreviewTooLargeError("Превышено разрешение изображения")
            if getattr(image, "is_animated", False):
                raise ClientError("Загрузите статичное изображение")
            media_type = _FORMATS[image.format or ""]
            image.verify()
    except Image.DecompressionBombError:
        raise ExpensePreviewTooLargeError("Превышено разрешение изображения") from None
    except UnidentifiedImageError, OSError, SyntaxError, ValueError:
        raise ClientError("Загрузите корректное изображение JPEG, PNG или WebP") from None
    return RecognitionImage(media_type, data)
