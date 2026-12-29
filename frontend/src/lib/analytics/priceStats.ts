import dayjs from "dayjs";
import { formatAmount } from "@/lib/moneyInput";
import type {
  AnalyticsRange,
  PositionPricePoint,
  PositionPriceTotals,
} from "@/types/api/analytics";

const DAY_MS = 86_400_000;
const MAX_TICKS = 5;

export interface PriceStat {
  label: string;
  value: string;
}

export function ruPlural(count: number, one: string, few: string, many: string): string {
  const mod10 = count % 10;
  const mod100 = count % 100;
  if (mod10 === 1 && mod100 !== 11) return one;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return few;
  return many;
}

export function productCaption(labels: { name: string; kind: "product" | "group" }[]): string {
  if (labels.length === 1) return labels[0]!.name;
  const products = labels.filter((item) => item.kind === "product").length;
  const groups = labels.filter((item) => item.kind === "group").length;
  const parts = [];
  if (products > 0) {
    parts.push(`${products} ${ruPlural(products, "товар", "товара", "товаров")}`);
  }
  if (groups > 0) {
    parts.push(`${groups} ${ruPlural(groups, "группа", "группы", "групп")}`);
  }
  return parts.join(" и ");
}

export function unpricedCaption(withoutUnit: number, otherUnit: number): string | null {
  const parts = [];
  if (withoutUnit > 0) {
    parts.push(
      `${withoutUnit} ${ruPlural(withoutUnit, "позиция", "позиции", "позиций")} без единицы`,
    );
  }
  if (otherUnit > 0) parts.push(`${otherUnit} в других единицах`);
  return parts.length > 0 ? `Не учтено в цене: ${parts.join(", ")}` : null;
}

export function formatDay(value: string): string {
  return dayjs(value).format("DD.MM.YYYY");
}

function formatChange(value: string): string {
  return `${Number(value) > 0 ? "+" : ""}${value}%`;
}

export function priceStats(totals: PositionPriceTotals, unitLabel: string): PriceStat[] {
  const price = (value: string) => `${formatAmount(value)} ${unitLabel}`;
  return [
    { label: "Минимум", value: `${price(totals.min_price)} · ${formatDay(totals.min_date)}` },
    { label: "Максимум", value: `${price(totals.max_price)} · ${formatDay(totals.max_date)}` },
    { label: "Средняя", value: price(totals.avg_price) },
    { label: "Последняя", value: price(totals.last_price) },
    ...(totals.change_percent === null
      ? []
      : [{ label: "Изменение", value: formatChange(totals.change_percent) }]),
  ];
}

/** Количество для подсказки: до шести значащих цифр, без хвоста периодической дроби. */
export function formatQuantity(value: string): string {
  return new Intl.NumberFormat("en-US", { useGrouping: false, maximumSignificantDigits: 6 }).format(
    Number(value),
  );
}

export function pricePointDetails(
  point: PositionPricePoint,
  currencyCode: string,
  unit: string,
): PriceStat[] {
  return [
    { label: "Цена", value: `${formatAmount(point.price)} ${currencyCode}/${unit}` },
    { label: "Сумма", value: `${formatAmount(point.amount)} ${currencyCode}` },
    { label: "Количество", value: `${formatQuantity(point.quantity)} ${unit}` },
    { label: "Позиций", value: String(point.position_count) },
  ];
}

/** Номер календарного дня в UTC, чтобы переход на летнее время не сдвигал ось. */
export function dayNumber(value: string): number {
  return Date.parse(`${value.slice(0, 10)}T00:00:00Z`) / DAY_MS;
}

export function formatDayNumber(day: number): string {
  const [, month, date] = new Date(day * DAY_MS).toISOString().slice(0, 10).split("-");
  return `${date}.${month}`;
}

export function priceAxis(
  points: PositionPricePoint[],
  range: AnalyticsRange,
): { domain: [number, number]; ticks: number[] } {
  const days = points.map((point) => dayNumber(point.date));
  const first = range.dateFrom ? dayNumber(range.dateFrom) : Math.min(...days);
  const last = range.dateTo ? dayNumber(range.dateTo) : Math.max(...days);
  if (first === last) return { domain: [first - 1, last + 1], ticks: [first] };
  const intervals = Math.min(MAX_TICKS - 1, last - first);
  const ticks = Array.from(
    { length: intervals + 1 },
    (_, index) => first + Math.round(((last - first) * index) / intervals),
  );
  return { domain: [first, last], ticks };
}
