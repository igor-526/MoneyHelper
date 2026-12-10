from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from core.schemas import IconName


class WalletUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    icon: IconName
    currency_id: UUID

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("name не может быть пустым")
        return stripped


class WalletCreate(WalletUpdate):
    auto_topup_category_id: UUID | None = None


class WalletAttach(BaseModel):
    model_config = ConfigDict(extra="forbid")

    wallet_id: UUID
    auto_topup_category_id: UUID | None = None


class WalletOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    icon: str
    currency_id: UUID
    auto_topup_category_id: UUID | None = None
    workspace_count: int = Field(ge=1)
    created_at: datetime
    updated_at: datetime | None
