from decimal import Decimal, localcontext

from pydantic import Field

from .base import Entity


class Currency(Entity):
    """Валюта из справочника."""

    code: str = Field(description="Код валюты, например USD")
    name: str = Field(description="Название валюты")
    decimal_places: int = Field(description="Число знаков после запятой в суммах этой валюты")

    def allocate(self, total: Decimal, weights: list[Decimal]) -> list[Decimal]:
        weight_sum = sum(weights)
        with localcontext(prec=100):
            units = int(total.scaleb(self.decimal_places))
            exact = [units * weight / weight_sum for weight in weights]
            shares = [int(share) for share in exact]
            priority = sorted(range(len(weights)), key=lambda index: exact[index] - shares[index], reverse=True)
            for index in priority[: units - sum(shares)]:
                shares[index] += 1
            return [Decimal(share).scaleb(-self.decimal_places) for share in shares]
