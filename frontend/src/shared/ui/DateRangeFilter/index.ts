export { DateRangeFilter, type DateRangeFilterProps } from "./DateRangeFilter";
export {
  DATE_RANGE_PRESETS,
  findActivePreset,
  type DateRange,
  type DateRangePreset,
} from "./dateRangePresets";

/** Диапазон дат в ISO; границы необязательны — без них backend считает весь период воркспейса. */
export interface DateRangeQuery {
  includeExcluded?: boolean;
  dateFrom?: string;
  dateTo?: string;
}
