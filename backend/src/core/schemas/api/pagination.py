from pydantic import Field

from ..baseschema import BaseSchema


class PageParams(BaseSchema):
    """Параметры постраничной выборки списка."""

    limit: int = Field(default=20, ge=1, le=100, description="Максимальное число элементов на странице")
    offset: int = Field(default=0, ge=0, description="Число пропускаемых элементов от начала списка")


class Page[T](BaseSchema):
    """Страница списка с общим числом элементов."""

    items: list[T] = Field(description="Элементы текущей страницы")
    total: int = Field(ge=0, description="Общее число элементов, подходящих под фильтры")
    limit: int = Field(description="Максимальное число элементов на странице из запроса")
    offset: int = Field(description="Число пропущенных элементов из запроса")
