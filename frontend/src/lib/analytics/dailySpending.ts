import dayjs, { type Dayjs } from "dayjs";
import { sumAmounts } from "./sumAmounts";
import type { AnalyticsBucket, AnalyticsDirection, AnalyticsRange } from "@/types/api/analytics";

export interface DailySpending {
  /** Календарный день `YYYY-MM-DD`. */
  day: string;
  amount: string;
}

const DAY_FORMAT = "YYYY-MM-DD";

function bucketAmount(bucket: AnalyticsBucket, direction: AnalyticsDirection): string {
  return direction === "income" ? bucket.income : bucket.expense;
}

/**
 * Операции по дням без пропусков: дни без операций получают `0`. Границы — заданный диапазон, а без него (весь период)
 * — первый и последний день с операциями.
 */
export function buildDailySpending(
  buckets: AnalyticsBucket[],
  range: AnalyticsRange,
  direction: AnalyticsDirection = "expense",
): DailySpending[] {
  const amountByDay = new Map(
    buckets.map((bucket) => [bucket.group_key, bucketAmount(bucket, direction)]),
  );
  const days = [...amountByDay.keys()].sort();
  const first = range.dateFrom ? dayjs(range.dateFrom) : days[0] ? dayjs(days[0]) : undefined;
  const last = range.dateTo ? dayjs(range.dateTo) : days.at(-1) ? dayjs(days.at(-1)) : undefined;
  if (first === undefined || last === undefined) return [];

  const series: DailySpending[] = [];
  for (let day: Dayjs = first.startOf("day"); !day.isAfter(last); day = day.add(1, "day")) {
    const key = day.format(DAY_FORMAT);
    series.push({ day: key, amount: amountByDay.get(key) ?? "0" });
  }
  return series;
}

/** Только даты, присутствующие в ответе аналитики; нулевой итог операции тоже сохраняет дату. */
export function spendingChartSeries(
  buckets: AnalyticsBucket[],
  direction: AnalyticsDirection = "expense",
): DailySpending[] {
  return [...buckets]
    .sort((left, right) => left.group_key.localeCompare(right.group_key))
    .map((bucket) => ({ day: bucket.group_key, amount: bucketAmount(bucket, direction) }));
}

export function totalSpending(series: DailySpending[]): string {
  return sumAmounts(series.map((point) => point.amount));
}
