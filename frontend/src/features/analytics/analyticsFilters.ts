import { hasActiveTagFilter } from "@/features/tags/tagFilter";

/** Фильтры аналитики: мультивыбор по кошелькам, категориям и тегам. */
export interface AnalyticsFilterState {
  walletIds?: string[];
  categoryIds?: string[];
  tags?: string[];
  untagged?: boolean;
}

export const EMPTY_ANALYTICS_FILTERS: AnalyticsFilterState = {};

/** Число заданных фильтров — для значка на кнопке «Фильтры». */
export function countAnalyticsFilters(filters: AnalyticsFilterState): number {
  return (
    [filters.walletIds, filters.categoryIds].filter((value) => value !== undefined).length +
    (hasActiveTagFilter(filters) ? 1 : 0)
  );
}
