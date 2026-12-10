/** Фильтры аналитики: мультивыбор по кошелькам и категориям. */
export interface AnalyticsFilterState {
  walletIds?: string[];
  categoryIds?: string[];
}

export const EMPTY_ANALYTICS_FILTERS: AnalyticsFilterState = {};

/** Число заданных фильтров — для значка на кнопке «Фильтры». */
export function countAnalyticsFilters(filters: AnalyticsFilterState): number {
  return [filters.walletIds, filters.categoryIds].filter((value) => value !== undefined).length;
}
