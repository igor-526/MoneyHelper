import type { Dayjs } from "dayjs";

export type DateRange = [Dayjs, Dayjs];

export interface DateRangePreset {
  key: string;
  label: string;
  range: (now: Dayjs) => DateRange;
}

/** Диапазон дат в ISO; границы необязательны — без них backend считает весь период воркспейса. */
export interface DateRangeQuery {
  includeExcluded?: boolean;
  dateFrom?: string;
  dateTo?: string;
}
