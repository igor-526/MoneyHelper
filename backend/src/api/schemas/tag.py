from pydantic import BaseModel, ConfigDict

from core.entities import CategoryType


class TagListParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: CategoryType | None = None


class TagsOut(BaseModel):
    items: list[str]
