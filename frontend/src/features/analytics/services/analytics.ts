import { z } from "zod";
import { idSchema, moneySchema, parseResponse } from "@/lib/apiSchemas";
import { toTagQueryParams } from "@/lib/tagFilter";
import type { ApiClient } from "@/types/ApiClient";
import type {
  AnalyticsFilters,
  AnalyticsResult,
  PositionAnalyticsFilters,
  PositionAnalyticsResult,
} from "@/types/api/analytics";

const bucketSchema = z.object({ group_key: idSchema, income: moneySchema, expense: moneySchema });
const decimalSchema = z.string().regex(/^-?\d+(?:\.\d+)?$/);

const analyticsSchema = z.object({
  display_currency_id: idSchema,
  buckets: z.array(bucketSchema),
  unconverted_currencies: z.array(idSchema),
}) satisfies z.ZodType<AnalyticsResult>;

const positionAnalyticsSchema = z.object({
  display_currency_id: idSchema,
  unconverted_currencies: z.array(idSchema),
  missing_ids: z.array(idSchema),
  mode: z.enum(["sum", "price"]),
  buckets: z.array(bucketSchema).nullable().optional(),
  unit_kind: z.string().nullable().optional(),
  unit_label: z.string().nullable().optional(),
  available_unit_kinds: z
    .array(
      z.object({
        unit_kind: z.string(),
        unit_label: z.string(),
        position_count: z.int().nonnegative(),
      }),
    )
    .nullable()
    .optional(),
  points: z
    .array(
      z.object({
        date: z.string(),
        price: moneySchema,
        amount: moneySchema,
        quantity: decimalSchema,
        position_count: z.int().nonnegative(),
      }),
    )
    .nullable()
    .optional(),
  totals: z
    .object({
      min_price: moneySchema,
      min_date: z.string(),
      max_price: moneySchema,
      max_date: z.string(),
      avg_price: moneySchema,
      last_price: moneySchema,
      change_percent: z.string().nullable(),
    })
    .nullable()
    .optional(),
  unpriced_without_unit: z.int().nonnegative().nullable().optional(),
  unpriced_other_unit: z.int().nonnegative().nullable().optional(),
}) satisfies z.ZodType<PositionAnalyticsResult>;

export async function getAnalytics(
  api: ApiClient,
  workspaceId: string,
  filters: AnalyticsFilters,
  signal: AbortSignal,
) {
  return parseResponse(
    analyticsSchema,
    await api.get(`/api/workspaces/${workspaceId}/analytics`, {
      query: {
        include_excluded: filters.includeExcluded || undefined,
        date_from: filters.dateFrom,
        date_to: filters.dateTo,
        group_by: filters.groupBy,
        type: filters.type,
        wallet_ids: filters.walletIds?.join(","),
        category_ids: filters.categoryIds?.join(","),
        ...toTagQueryParams(filters),
      },
      signal,
    }),
  );
}

export async function getPositionAnalytics(
  api: ApiClient,
  workspaceId: string,
  filters: PositionAnalyticsFilters,
  signal: AbortSignal,
) {
  return parseResponse(
    positionAnalyticsSchema,
    await api.get(`/api/workspaces/${workspaceId}/analytics/positions`, {
      query: {
        include_excluded: filters.includeExcluded || undefined,
        date_from: filters.dateFrom,
        date_to: filters.dateTo,
        mode: filters.mode,
        unit_kind: filters.unitKind,
        product_ids: filters.productIds?.join(","),
        group_ids: filters.productGroupIds?.join(","),
        wallet_ids: filters.walletIds?.join(","),
        category_ids: filters.categoryIds?.join(","),
        ...toTagQueryParams(filters),
      },
      signal,
    }),
  );
}
