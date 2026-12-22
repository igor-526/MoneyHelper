import { z } from "zod";
import { idSchema, moneySchema, parseResponse } from "@/lib/apiSchemas";
import { toTagQueryParams } from "@/lib/tagFilter";
import type { ApiClient } from "@/types/ApiClient";
import type { AnalyticsFilters, AnalyticsResult } from "@/types/api/analytics";

const analyticsSchema = z.object({
  display_currency_id: idSchema,
  buckets: z.array(z.object({ group_key: idSchema, income: moneySchema, expense: moneySchema })),
  unconverted_currencies: z.array(idSchema),
}) satisfies z.ZodType<AnalyticsResult>;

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
