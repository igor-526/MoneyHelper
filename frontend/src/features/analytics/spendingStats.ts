import { formatStatisticUnits } from "@/shared/lib/formatStatistic";
import type { DailySpending } from "./dailySpending";

export interface SpendingStat {
  label: "Сумма" | "Минимум" | "Максимум" | "Средняя" | "Медиана";
  value: string;
}

function scaleOf(value: string): number {
  return (value.split(".")[1] ?? "").length;
}

function unitsOf(value: string, scale: number): bigint {
  const [integer = "0", fraction = ""] = value.split(".");
  return BigInt(integer + fraction.padEnd(scale, "0"));
}

export function spendingStats(series: DailySpending[]): SpendingStat[] {
  if (series.length === 0) return [];
  const scale = Math.max(...series.map((item) => scaleOf(item.amount)));
  const values = series
    .map((item) => unitsOf(item.amount, scale))
    .sort((left, right) => (left < right ? -1 : 1));
  const total = values.reduce((sum, value) => sum + value, 0n);
  const middle = Math.floor(values.length / 2);
  const median =
    values.length % 2 === 0
      ? formatStatisticUnits(values[middle - 1]! + values[middle]!, scale, 2n)
      : formatStatisticUnits(values[middle]!, scale);
  return [
    { label: "Сумма", value: formatStatisticUnits(total, scale) },
    { label: "Минимум", value: formatStatisticUnits(values[0]!, scale) },
    { label: "Максимум", value: formatStatisticUnits(values.at(-1)!, scale) },
    { label: "Средняя", value: formatStatisticUnits(total, scale, BigInt(values.length)) },
    { label: "Медиана", value: median },
  ];
}
