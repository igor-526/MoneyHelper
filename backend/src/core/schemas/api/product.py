from datetime import datetime
from uuid import UUID

from pydantic import ConfigDict, Field, field_validator, model_validator

from core.entities import PRODUCT_GROUP_NAME_LENGTH

from ..baseschema import BaseSchema, Money
from .pagination import PageParams


class ProductListParams(PageParams):
    """Параметры списка товаров воркспейса."""

    model_config = ConfigDict(extra="forbid")

    search: str | None = Field(default=None, max_length=300, description="Подстрока наименования без учёта регистра")
    ungrouped: bool = Field(default=False, description="Только товары, не входящие ни в одну группу")
    group_id: UUID | None = Field(default=None, description="Только прямые товары указанной группы")


class ProductOut(BaseSchema):
    """Товар со статистикой покупок."""

    id: UUID = Field(description="Идентификатор товара")
    name: str = Field(description="Наименование товара")
    purchase_count: int = Field(description="Число позиций расходов с этим товаром")
    last_purchase_date: datetime | None = Field(description="Дата последней покупки")
    last_amount: Money | None = Field(description="Стоимость последней позиции")
    last_quantity: Money | None = Field(description="Количество в последней позиции")
    last_unit: str | None = Field(description="Единица измерения последней позиции")
    last_currency_code: str | None = Field(description="Код валюты последней позиции")
    group_count: int = Field(description="Число групп, в которые входит товар")


class ProductGroupListParams(PageParams):
    """Параметры списка групп товаров."""

    model_config = ConfigDict(extra="forbid")

    search: str | None = Field(default=None, max_length=PRODUCT_GROUP_NAME_LENGTH, description="Подстрока названия")
    root: bool = Field(default=False, description="Только корневые группы без родителей")
    parent_id: UUID | None = Field(default=None, description="Только прямые подгруппы указанной группы")


class ProductGroupOut(BaseSchema):
    """Группа товаров с числом прямых элементов."""

    id: UUID = Field(description="Идентификатор группы")
    name: str = Field(description="Название группы")
    product_count: int = Field(description="Число прямых товаров")
    group_count: int = Field(description="Число прямых подгрупп")
    parent_count: int = Field(description="Число родительских групп")


class ProductGroupRefOut(BaseSchema):
    """Краткая ссылка на группу."""

    id: UUID = Field(description="Идентификатор группы")
    name: str = Field(description="Название группы")


class ProductDetailOut(ProductOut):
    """Товар со списком групп, в которые он входит."""

    groups: list[ProductGroupRefOut] = Field(description="Группы товара")


class ProductGroupDetailOut(ProductGroupOut):
    """Группа с подгруппами, товарами и родителями."""

    parents: list[ProductGroupRefOut] = Field(description="Родительские группы")
    groups: list[ProductGroupOut] = Field(description="Прямые подгруппы")
    products: list[ProductOut] = Field(description="Прямые товары")


class ProductGroupCreate(BaseSchema):
    """Данные для создания группы товаров."""

    name: str = Field(min_length=1, max_length=PRODUCT_GROUP_NAME_LENGTH, description="Название группы")
    parent_ids: list[UUID] = Field(default_factory=list, max_length=100, description="Группы, в которые добавить")

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("name не может быть пустым")
        return stripped


class ProductGroupRename(BaseSchema):
    """Новое название группы товаров."""

    name: str = Field(min_length=1, max_length=PRODUCT_GROUP_NAME_LENGTH, description="Название группы")

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("name не может быть пустым")
        return stripped


class ProductGroupLinksAdd(BaseSchema):
    """Пакетное добавление товаров и групп в целевые группы."""

    parent_ids: list[UUID] = Field(min_length=1, max_length=100, description="Целевые группы")
    product_ids: list[UUID] = Field(default_factory=list, max_length=1000, description="Добавляемые товары")
    group_ids: list[UUID] = Field(default_factory=list, max_length=1000, description="Добавляемые группы")

    @model_validator(mode="after")
    def require_items(self) -> ProductGroupLinksAdd:
        if not self.product_ids and not self.group_ids:
            raise ValueError("Укажите товары или группы")
        return self


class ProductGroupLinksDelete(BaseSchema):
    """Пакетное удаление связей из одной группы."""

    parent_id: UUID = Field(description="Группа, из которой убрать элементы")
    product_ids: list[UUID] = Field(default_factory=list, max_length=1000, description="Убираемые товары")
    group_ids: list[UUID] = Field(default_factory=list, max_length=1000, description="Убираемые подгруппы")


class ForbiddenParentsOut(BaseSchema):
    """Группы, добавление в которые создаст цикл."""

    ids: list[UUID] = Field(description="Идентификаторы: сама группа и все её потомки")
