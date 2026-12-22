from datetime import datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, BeforeValidator, PlainSerializer

from core.entities import MAX_FILTER_TAGS, normalize_tags

COMMENT_MAX_LENGTH = 1000
MAX_ATTACHED_FILES = 20


def validate_local_datetime(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is not None:
        raise ValueError("Дата и время должны быть указаны без часового пояса")
    return value


def normalize_comment_text(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def split_ids(value: object) -> object:
    if isinstance(value, str):
        return value.split(",") if value else []
    if isinstance(value, list) and len(value) == 1 and isinstance(value[0], str):
        return value[0].split(",") if value[0] else []
    return value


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


OperationIds = Annotated[list[UUID], BeforeValidator(split_ids)]

TagList = Annotated[list[str], BeforeValidator(split_tags), AfterValidator(_validate_filter_tags)]

WorkspaceAmount = Annotated[Decimal, PlainSerializer(lambda value: format(value, "f"), return_type=str)]
