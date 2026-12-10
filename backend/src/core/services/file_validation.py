import re
from dataclasses import dataclass
from io import BytesIO

from PIL import Image, UnidentifiedImageError

from core.exceptions import ClientError, FileTooLargeError

MAX_STEM_LENGTH = 180
MAX_ORIGINAL_FILENAME_LENGTH = 255

FORBIDDEN_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".exe",
        ".dll",
        ".com",
        ".scr",
        ".pif",
        ".bat",
        ".cmd",
        ".sh",
        ".bash",
        ".zsh",
        ".csh",
        ".ksh",
        ".ps1",
        ".psm1",
        ".psd1",
        ".vbs",
        ".vbe",
        ".wsf",
        ".wsh",
        ".msi",
        ".msp",
        ".mst",
        ".apk",
        ".aab",
        ".ipa",
        ".dmg",
        ".pkg",
        ".app",
        ".deb",
        ".rpm",
        ".appimage",
        ".run",
        ".bin",
        ".elf",
        ".so",
        ".dylib",
        ".sys",
        ".drv",
        ".js",
        ".mjs",
        ".cjs",
        ".ts",
        ".tsx",
        ".jsx",
        ".html",
        ".htm",
        ".xhtml",
        ".shtml",
        ".svg",
        ".svgz",
        ".php",
        ".phtml",
        ".phar",
        ".py",
        ".pyc",
        ".pyo",
        ".pyw",
        ".rb",
        ".pl",
        ".cgi",
        ".jsp",
        ".jspx",
        ".asp",
        ".aspx",
        ".jar",
        ".war",
        ".ear",
        ".class",
        ".wasm",
        ".hta",
        ".lnk",
        ".url",
        ".reg",
        ".inf",
        ".cpl",
        ".chm",
        ".iso",
        ".img",
        ".swf",
        ".mht",
        ".mhtml",
    }
)

ALLOWED_IMAGE_EXTENSIONS: dict[str, tuple[str, str]] = {
    ".jpg": ("image/jpeg", "JPEG"),
    ".jpeg": ("image/jpeg", "JPEG"),
    ".png": ("image/png", "PNG"),
    ".webp": ("image/webp", "WEBP"),
    ".gif": ("image/gif", "GIF"),
    ".bmp": ("image/bmp", "BMP"),
    ".avif": ("image/avif", "AVIF"),
}

ALLOWED_DOCUMENT_EXTENSIONS: dict[str, str] = {
    ".pdf": "application/pdf",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xls": "application/vnd.ms-excel",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".ppt": "application/vnd.ms-powerpoint",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".odt": "application/vnd.oasis.opendocument.text",
    ".ods": "application/vnd.oasis.opendocument.spreadsheet",
    ".odp": "application/vnd.oasis.opendocument.presentation",
    ".csv": "text/csv",
    ".txt": "text/plain",
    ".rtf": "application/rtf",
    ".md": "text/markdown",
    ".json": "application/json",
    ".xml": "application/xml",
    ".zip": "application/zip",
    ".rar": "application/vnd.rar",
    ".7z": "application/x-7z-compressed",
}

TEXT_EXTENSIONS: frozenset[str] = frozenset({".csv", ".txt", ".rtf", ".md", ".json", ".xml"})

_EXECUTABLE_SIGNATURES: tuple[bytes, ...] = (
    b"MZ",
    b"\x7fELF",
    b"\xfe\xed\xfa\xce",
    b"\xfe\xed\xfa\xcf",
    b"\xce\xfa\xed\xfe",
    b"\xcf\xfa\xed\xfe",
    b"\xca\xfe\xba\xbe",
    b"#!",
)

_ACTIVE_WEB_MARKERS: tuple[str, ...] = (
    "<!doctype html",
    "<html",
    "<script",
    "<svg",
    "<?php",
)

_UNSAFE_STEM_CHARS = re.compile(r"[^\w.\-]+", re.UNICODE)
_MULTI_UNDERSCORE = re.compile(r"_{2,}")
_MULTI_DOT = re.compile(r"\.{2,}")


@dataclass(frozen=True, slots=True)
class ValidatedFile:
    original_filename: str
    stem: str
    extension: str
    content_type: str
    size_bytes: int
    image_width: int | None = None
    image_height: int | None = None
    is_animated: bool | None = None


def sanitize_filename(original_filename: str | None) -> tuple[str, str, str]:
    base = (original_filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    base = "".join(ch for ch in base if ord(ch) >= 32 and ord(ch) != 127)
    base = base.strip().lstrip(".")
    if "." not in base:
        raise ClientError("Укажите файл с допустимым расширением")
    raw_stem, raw_ext = base.rsplit(".", 1)
    if not raw_ext:
        raise ClientError("Укажите файл с допустимым расширением")

    extension = f".{raw_ext.lower()}"
    if extension in FORBIDDEN_EXTENSIONS or (
        extension not in ALLOWED_IMAGE_EXTENSIONS and extension not in ALLOWED_DOCUMENT_EXTENSIONS
    ):
        raise ClientError("Недопустимый тип файла")

    stem = _UNSAFE_STEM_CHARS.sub("_", raw_stem)
    stem = _MULTI_DOT.sub(".", stem)
    stem = _MULTI_UNDERSCORE.sub("_", stem)
    stem = stem.strip("._ ")
    stem = stem[:MAX_STEM_LENGTH].rstrip("._ ")
    if not stem:
        stem = "file"

    clean_original = base[:MAX_ORIGINAL_FILENAME_LENGTH]
    return clean_original, stem, extension


def _check_dangerous_signatures(data: bytes, extension: str) -> None:
    if data.startswith(_EXECUTABLE_SIGNATURES):
        raise ClientError("Недопустимое содержимое файла")

    prefix_text = data[:4096].decode("utf-8", errors="ignore").lstrip("\ufeff \t\r\n").lower()
    if any(prefix_text.startswith(marker) for marker in _ACTIVE_WEB_MARKERS):
        raise ClientError("Недопустимое содержимое файла")
    if extension in TEXT_EXTENSIONS and any(marker in prefix_text for marker in _ACTIVE_WEB_MARKERS):
        raise ClientError("Недопустимое содержимое файла")


def _validate_image(data: bytes, expected_format: str) -> tuple[int | None, int | None, bool | None]:
    try:
        with Image.open(BytesIO(data), formats=[expected_format]) as image:
            width, height = image.size
            is_animated = bool(getattr(image, "is_animated", False))
            image.verify()
        if width <= 0 or height <= 0:
            raise ClientError("Повреждённый или неподдерживаемый файл изображения")
        return width, height, is_animated
    except Image.DecompressionBombError, UnidentifiedImageError, OSError, SyntaxError, ValueError:
        if expected_format == "AVIF" and _is_valid_avif_container(data):
            return None, None, None
        raise ClientError("Повреждённый или неподдерживаемый файл изображения") from None


def _is_valid_avif_container(data: bytes) -> bool:
    if len(data) < 12 or data[4:8] != b"ftyp":
        return False
    return any(brand in data[8:32] for brand in (b"avif", b"avis"))


def validate_file(original_filename: str | None, data: bytes, *, max_bytes: int) -> ValidatedFile:
    size = len(data)
    if size == 0:
        raise ClientError("Файл не может быть пустым")
    if size > max_bytes:
        raise FileTooLargeError("Превышен допустимый размер файла")

    clean_original, stem, extension = sanitize_filename(original_filename)
    _check_dangerous_signatures(data, extension)

    if extension in ALLOWED_IMAGE_EXTENSIONS:
        content_type, pil_format = ALLOWED_IMAGE_EXTENSIONS[extension]
        width, height, is_animated = _validate_image(data, pil_format)
        return ValidatedFile(
            original_filename=clean_original,
            stem=stem,
            extension=extension,
            content_type=content_type,
            size_bytes=size,
            image_width=width,
            image_height=height,
            is_animated=is_animated,
        )

    if extension == ".pdf" and not data.startswith(b"%PDF-"):
        raise ClientError("Некорректный PDF-файл")

    return ValidatedFile(
        original_filename=clean_original,
        stem=stem,
        extension=extension,
        content_type=ALLOWED_DOCUMENT_EXTENSIONS[extension],
        size_bytes=size,
    )
