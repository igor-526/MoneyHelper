import type { CurrencyDto, Currency } from "@/types/api/currencies";

export function mapCurrency(dto: CurrencyDto): Currency {
  return { id: dto.id, code: dto.code, name: dto.name, decimalPlaces: dto.decimal_places };
}
