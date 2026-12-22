import { z } from "zod";
import { idSchema, moneySchema, rateSchema, parseResponse } from "@/lib/apiSchemas";
import type { ApiClient } from "@/types/ApiClient";
import type { ExchangeRateHistory, ExchangeRates } from "@/types/api/exchange-rates";
import type { DateRangeQuery } from "@/types/dateRange";
import type { TagQueryParams } from "@/types/tagFilter";

const pointsSchema = z.array(z.object({ date: z.iso.date(), rate: rateSchema }));
const historySchema = z.object({
  base_currency_id: idSchema,
  quote_currency_id: idSchema,
  points: pointsSchema,
  wallet_points: z.record(idSchema, pointsSchema),
}) satisfies z.ZodType<ExchangeRateHistory>;

const currencySchema = z.object({ id: idSchema, code: z.string() });
const sourceSchema = z.object({
  id: idSchema,
  name: z.string(),
  rate: z.object({ workspace_amount: moneySchema, wallet_amount: moneySchema }).nullable(),
  fixed_rates: z.array(z.object({ target_currency: currencySchema, rate: rateSchema })),
});
const exchangeRatesSchema = z.object({
  workspace_currency: currencySchema,
  currencies: z.array(z.object({ currency: currencySchema, wallets: z.array(sourceSchema) })),
}) satisfies z.ZodType<ExchangeRates>;

export async function getExchangeRateHistory(
  api: ApiClient,
  workspaceId: string,
  currencyId: string | undefined,
  range: DateRangeQuery,
  walletId: string | undefined,
  tagQuery: TagQueryParams,
  signal: AbortSignal,
) {
  return parseResponse(
    historySchema,
    await api.get(`/api/workspaces/${workspaceId}/analytics/rates`, {
      query: {
        currency_id: currencyId,
        wallet_id: walletId,
        include_excluded: range.includeExcluded || undefined,
        date_from: range.dateFrom,
        date_to: range.dateTo?.replace(/T23:59:59$/, "T23:59:59.999999"),
        ...tagQuery,
      },
      signal,
    }),
  );
}

export async function getExchangeRates(api: ApiClient, workspaceId: string, signal: AbortSignal) {
  return parseResponse(
    exchangeRatesSchema,
    await api.get(`/api/workspaces/${workspaceId}/exchange-rates`, { signal }),
  );
}
