import { formatStatisticUnits } from "@/shared/lib/formatStatistic";
import type { ExchangeRatePoint } from "./useExchangeRateHistory";

const RATE_SCALE = 10;
const RATE_FACTOR = 10n ** BigInt(RATE_SCALE);

export interface RateStat {
  label: "Минимум" | "Максимум" | "Средняя";
  value: string;
}

function unitsOf(value: string): bigint {
  const [integer = "0", fraction = ""] = value.split(".");
  return (
    BigInt(integer) * RATE_FACTOR + BigInt(fraction.padEnd(RATE_SCALE, "0").slice(0, RATE_SCALE))
  );
}

export function rateStats(points: ExchangeRatePoint[]): RateStat[] {
  if (points.length === 0) return [];
  const values = points
    .map((point) => unitsOf(point.rate))
    .sort((left, right) => (left < right ? -1 : 1));
  const total = values.reduce((sum, value) => sum + value, 0n);
  return [
    { label: "Минимум", value: formatStatisticUnits(values[0]!, RATE_SCALE) },
    { label: "Максимум", value: formatStatisticUnits(values.at(-1)!, RATE_SCALE) },
    { label: "Средняя", value: formatStatisticUnits(total, RATE_SCALE, BigInt(values.length)) },
  ];
}
