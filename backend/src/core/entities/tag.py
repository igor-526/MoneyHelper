from collections.abc import Sequence

from core.exceptions import ClientError

TAG_MAX_LENGTH = 50
MAX_TAGS_PER_OPERATION = 20
MAX_FILTER_TAGS = 100


def normalize_tag(raw: str) -> str:
    if not isinstance(raw, str):
        raise ValueError("Тег должен быть строкой")
    tag = raw.strip().lower()
    if not tag:
        raise ValueError("Тег не может быть пустым")
    if len(tag) > TAG_MAX_LENGTH:
        raise ValueError(f"Длина тега не должна превышать {TAG_MAX_LENGTH} символов")
    if "#" in tag:
        raise ValueError("Тег не должен содержать символ #")
    if "," in tag:
        raise ValueError("Тег не должен содержать запятую")
    if any(ch.isspace() for ch in tag):
        raise ValueError("Тег не должен содержать пробелы")
    return tag


def normalize_tags(raw: Sequence[str], *, max_count: int | None = MAX_TAGS_PER_OPERATION) -> tuple[str, ...]:
    unique = tuple(dict.fromkeys(normalize_tag(item) for item in raw))
    if max_count is not None and len(unique) > max_count:
        raise ValueError(f"Количество тегов не должно превышать {max_count}")
    return unique


def parse_operation_tags(raw: Sequence[str]) -> tuple[str, ...]:
    try:
        return normalize_tags(raw)
    except ValueError as exc:
        raise ClientError(str(exc)) from exc
