from typing import Annotated

from pydantic import AfterValidator, BeforeValidator

from core.schemas.tags import MAX_FILTER_TAGS, TagFilter, normalize_tags


def split_tags(value: object) -> object:
    if isinstance(value, str):
        return value.split(",") if value else []
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        if len(value) == 1 and value[0] == "":
            return []
        result: list[str] = []
        for item in value:
            result.extend(item.split(","))
        return result
    return value


def _validate_filter_tags(value: list[str]) -> list[str]:
    return list(normalize_tags(value, max_count=MAX_FILTER_TAGS))


TagList = Annotated[list[str], BeforeValidator(split_tags), AfterValidator(_validate_filter_tags)]


def build_tag_filter(tags: list[str] | None, untagged: bool) -> TagFilter | None:
    tag_filter = TagFilter(tags=tuple(tags) if tags is not None else None, untagged=untagged)
    return tag_filter if tag_filter.is_active else None
