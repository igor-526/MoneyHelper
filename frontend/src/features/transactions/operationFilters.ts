import dayjs, { type Dayjs } from "dayjs";
import { hasActiveTagFilter, parseTagFilterFromUrl } from "@/features/tags/tagFilter";

/** Фильтры вкладки операций; `categoryIds` есть только у вкладок с категориями (расход, пополнение). */
export interface OperationFiltersState {
  walletIds?: string[];
  categoryIds?: string[];
  tags?: string[];
  untagged?: boolean;
  commentQuery?: string;
  dateRange: [Dayjs, Dayjs] | null; // null = без фильтра
}

export const EMPTY_OPERATION_FILTERS: OperationFiltersState = {
  dateRange: null,
};

export const URL_FILTER_PARAMS = [
  "category_ids",
  "wallet_ids",
  "tags",
  "untagged",
  "date_from",
  "date_to",
] as const;

const ISO_DATE_PATTERN = /^\d{4}-\d{2}-\d{2}$/;

function parseIdList(raw: string | null): string[] | undefined {
  if (raw === null) return undefined;
  if (raw === "") return [];
  return raw
    .split(",")
    .map((part) => part.trim())
    .filter(Boolean);
}

function parseIsoDate(raw: string | null): Dayjs | null {
  if (!raw || !ISO_DATE_PATTERN.test(raw)) return null;
  const parsed = dayjs(raw);
  if (!parsed.isValid() || parsed.format("YYYY-MM-DD") !== raw) return null;
  return parsed;
}

function parseDateRange(fromRaw: string | null, toRaw: string | null): [Dayjs, Dayjs] | null {
  const from = parseIsoDate(fromRaw);
  const to = parseIsoDate(toRaw);
  if (!from || !to || from.isAfter(to)) return null;
  return [from, to];
}

export function hasUrlFilterParams(searchParams: URLSearchParams): boolean {
  return URL_FILTER_PARAMS.some((param) => searchParams.has(param));
}

/** Разбирает фильтры вкладки из query-параметров URL (`/transactions?...`). */
export function parseOperationFiltersFromUrl(searchParams: URLSearchParams): OperationFiltersState {
  const next: OperationFiltersState = {
    dateRange: parseDateRange(searchParams.get("date_from"), searchParams.get("date_to")),
  };
  const walletIds = parseIdList(searchParams.get("wallet_ids"));
  if (walletIds !== undefined) next.walletIds = walletIds;
  const categoryIds = parseIdList(searchParams.get("category_ids"));
  if (categoryIds !== undefined) next.categoryIds = categoryIds;
  const tagFilter = parseTagFilterFromUrl(searchParams);
  if (tagFilter.tags !== undefined) next.tags = tagFilter.tags;
  if (tagFilter.untagged) next.untagged = true;
  return next;
}

/** Число заданных фильтров — для значка на кнопке «Фильтры». */
export function countActiveFilters(filters: OperationFiltersState): number {
  return (
    [filters.walletIds, filters.categoryIds, filters.dateRange].filter(
      (value) => value !== undefined && value !== null,
    ).length + (hasActiveTagFilter(filters) ? 1 : 0)
  );
}
