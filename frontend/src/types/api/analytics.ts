export type GroupBy = "wallet" | "category" | "currency" | "day";
export type AnalyticsDirection = "expense" | "income";

/** Форма элемента `buckets` ответа backend (`AnalyticsBucketOut`) — без camelCase-маппинга. */
export interface AnalyticsBucket {
  group_key: string;
  income: string;
  expense: string;
}

/** Форма ответа backend (`AnalyticsOut`) — без camelCase-маппинга, тот же принцип, что у `Wallet`/`Transaction`. */
export interface AnalyticsResult {
  display_currency_id: string;
  buckets: AnalyticsBucket[];
  unconverted_currencies: string[];
}

/** Диапазон дат в ISO; границы необязательны — без них backend считает весь период воркспейса. */
export interface AnalyticsRange {
  includeExcluded?: boolean;
  dateFrom?: string;
  dateTo?: string;
}

/** Вход `useAnalytics`: срез, тип операций, диапазон и отбор. Валюта отображения — всегда валюта воркспейса. */
export interface AnalyticsFilters extends AnalyticsRange {
  groupBy: GroupBy;
  type?: AnalyticsDirection;
  walletIds?: string[];
  categoryIds?: string[];
  tags?: string[];
  untagged?: boolean;
}

export type PositionAnalyticsMode = "sum" | "price";

export interface PositionAnalyticsFilters extends AnalyticsRange {
  productIds?: string[];
  productGroupIds?: string[];
  mode: PositionAnalyticsMode;
  unitKind?: string;
  walletIds?: string[];
  categoryIds?: string[];
  tags?: string[];
  untagged?: boolean;
}

export interface PositionUnitKind {
  unit_kind: string;
  unit_label: string;
  position_count: number;
}

export interface PositionPricePoint {
  date: string;
  price: string;
  amount: string;
  quantity: string;
  position_count: number;
}

export interface PositionPriceTotals {
  min_price: string;
  min_date: string;
  max_price: string;
  max_date: string;
  avg_price: string;
  last_price: string;
  change_percent: string | null;
}

export interface PositionAnalyticsResult {
  display_currency_id: string;
  unconverted_currencies: string[];
  missing_ids: string[];
  mode: PositionAnalyticsMode;
  buckets?: AnalyticsBucket[] | null;
  unit_kind?: string | null;
  unit_label?: string | null;
  available_unit_kinds?: PositionUnitKind[] | null;
  points?: PositionPricePoint[] | null;
  totals?: PositionPriceTotals | null;
  unpriced_without_unit?: number | null;
  unpriced_other_unit?: number | null;
}
