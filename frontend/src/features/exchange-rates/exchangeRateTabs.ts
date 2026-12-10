import type { ComponentType } from "react";
import { FixedRatesSection } from "@/features/fixed-rates/FixedRatesSection";
import { CalculatorTab } from "./CalculatorTab";
import { RateHistoryTab } from "./RateHistoryTab";

export type ExchangeRateTabKey = "calculator" | "rate" | "fixed-rates";

/** Вкладка раздела «Курс». Новая вкладка — новая строка таблицы `EXCHANGE_RATE_TABS`. */
export interface ExchangeRateTab {
  key: ExchangeRateTabKey;
  label: string;
  Panel: ComponentType;
}

export const EXCHANGE_RATE_TABS: readonly ExchangeRateTab[] = [
  { key: "calculator", label: "Калькулятор", Panel: CalculatorTab },
  { key: "rate", label: "Курс", Panel: RateHistoryTab },
  { key: "fixed-rates", label: "Ручные курсы", Panel: FixedRatesSection },
];

export const DEFAULT_EXCHANGE_RATE_TAB = EXCHANGE_RATE_TABS[0]!;

export function findExchangeRateTab(key: string | null): ExchangeRateTab {
  return EXCHANGE_RATE_TABS.find((tab) => tab.key === key) ?? DEFAULT_EXCHANGE_RATE_TAB;
}
