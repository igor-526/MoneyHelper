from decimal import Decimal
from uuid import UUID

from core.entities import Currency
from core.exceptions import ClientError
from core.protocols.repositories import CurrencyByIdReaderProtocol


class MoneyValidationService:
    def __init__(self, currencies: CurrencyByIdReaderProtocol) -> None:
        self._currencies = currencies

    async def validate_leg_amount(self, currency_id: UUID, amount: Decimal) -> Currency:
        if amount <= 0:
            raise ClientError("Сумма должна быть положительной")
        currency = await self._currencies.get_by_id(currency_id)
        if currency is None:
            raise ClientError("Неизвестная валюта операции")
        self.validate_amount_precision(amount, currency)
        return currency

    @staticmethod
    def validate_amount_precision(amount: Decimal, currency: Currency) -> None:
        exponent = amount.as_tuple().exponent
        if isinstance(exponent, int) and exponent < 0 and -exponent > currency.decimal_places:
            raise ClientError(
                f"Сумма содержит больше {currency.decimal_places} знаков после запятой, "
                f"допустимых для валюты {currency.code}"
            )
