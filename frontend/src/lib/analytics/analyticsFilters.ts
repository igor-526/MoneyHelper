import { hasActiveTagFilter } from "@/lib/tagFilter";

/** Фильтры аналитики: мультивыбор по кошелькам, категориям, тегам и товарам. */
export interface AnalyticsFilterState {
  walletIds?: string[];
  categoryIds?: string[];
  tags?: string[];
  untagged?: boolean;
  productIds?: string[];
  productGroupIds?: string[];
}

export const EMPTY_ANALYTICS_FILTERS: AnalyticsFilterState = {};

export function hasProductFilter(filters: AnalyticsFilterState): boolean {
  return (filters.productIds?.length ?? 0) > 0 || (filters.productGroupIds?.length ?? 0) > 0;
}

/** Число заданных фильтров — для значка на кнопке «Фильтры». */
export function countAnalyticsFilters(
  filters: AnalyticsFilterState,
  options: { includeProducts?: boolean } = {},
): number {
  return (
    [filters.walletIds, filters.categoryIds].filter((value) => value !== undefined).length +
    (hasActiveTagFilter(filters) ? 1 : 0) +
    (options.includeProducts && hasProductFilter(filters) ? 1 : 0)
  );
}
