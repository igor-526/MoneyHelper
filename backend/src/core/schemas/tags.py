from collections.abc import Sequence
from dataclasses import dataclass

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


@dataclass(frozen=True)
class TagFilter:
    tags: tuple[str, ...] | None = None
    untagged: bool = False

    def __post_init__(self) -> None:
        if self.tags is not None:
            object.__setattr__(self, "tags", normalize_tags(self.tags, max_count=None))

    @property
    def is_active(self) -> bool:
        return self.tags is not None or self.untagged

    @property
    def is_empty_match(self) -> bool:
        return self.tags == () and not self.untagged

    def matches(self, operation_tags: Sequence[str]) -> bool:
        if not self.is_active:
            return True
        if self.is_empty_match:
            return False
        if self.untagged and not operation_tags:
            return True
        if self.tags:
            return bool(set(self.tags).intersection(operation_tags))
        return False
