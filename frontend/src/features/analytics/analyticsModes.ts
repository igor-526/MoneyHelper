import type { ComponentType } from "react";
import type { DateRange } from "@/shared/ui";
import type { AnalyticsDirection, AnalyticsRange } from "./Analytics";
import type { AnalyticsFilterState } from "./analyticsFilters";
import { CategoriesMode } from "./CategoriesMode";
import { SpendingMode } from "./SpendingMode";

export type AnalyticsModeKey = "categories" | "spending";

export interface AnalyticsModeProps {
  direction: AnalyticsDirection;
  range: AnalyticsRange;
  dateRange: DateRange | null;
  filters: AnalyticsFilterState;
  onFiltersChange: (next: AnalyticsFilterState) => void;
}

export interface AnalyticsDirectionOption {
  value: AnalyticsDirection;
  label: string;
}

export const ANALYTICS_DIRECTIONS: readonly AnalyticsDirectionOption[] = [
  { value: "expense", label: "Расход" },
  { value: "income", label: "Доход" },
];

export const DEFAULT_ANALYTICS_DIRECTION: AnalyticsDirection = "expense";

/** Режим аналитики — нижняя группа вкладок. Новый режим — новая строка таблицы. */
export interface AnalyticsMode {
  key: AnalyticsModeKey;
  labels: Record<AnalyticsDirection, string>;
  Panel: ComponentType<AnalyticsModeProps>;
}

export const ANALYTICS_MODES: readonly AnalyticsMode[] = [
  {
    key: "categories",
    labels: { expense: "Категории", income: "Категории" },
    Panel: CategoriesMode,
  },
  {
    key: "spending",
    labels: { expense: "Трата", income: "Пополнения" },
    Panel: SpendingMode,
  },
];

export const DEFAULT_ANALYTICS_MODE = ANALYTICS_MODES[0]!;
