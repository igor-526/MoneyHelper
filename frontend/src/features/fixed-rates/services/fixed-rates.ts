import { z } from "zod";
import {
  dateTimeSchema,
  emptySchema,
  idSchema,
  pageSchema,
  rateSchema,
  parseResponse,
} from "@/lib/apiSchemas";
import type { ApiClient } from "@/types/ApiClient";
import type { Page } from "@/types/Page";
import type { FixedRateValues, FixedRate } from "@/types/api/fixed-rates";

const fixedRateSchema = z.object({
  id: idSchema,
  wallet_id: idSchema,
  target_currency_id: idSchema,
  rate: rateSchema,
  occurred_at: dateTimeSchema,
}) satisfies z.ZodType<FixedRate>;
const fixedRatePageSchema = pageSchema(fixedRateSchema) satisfies z.ZodType<Page<FixedRate>>;

export async function getFixedRates(
  api: ApiClient,
  workspaceId: string,
  query: { limit: number; offset: number },
  signal: AbortSignal,
) {
  return parseResponse(
    fixedRatePageSchema,
    await api.get(`/api/workspaces/${workspaceId}/fixed-rates`, {
      query: { ...query },
      signal,
    }),
  );
}

export async function saveFixedRate(
  api: ApiClient,
  workspaceId: string,
  id: string | undefined,
  values: FixedRateValues,
) {
  const url = `/api/workspaces/${workspaceId}/fixed-rates`;
  return parseResponse(
    fixedRateSchema,
    await (id ? api.put(`${url}/${id}`, values) : api.post(url, values)),
  );
}

export async function deleteFixedRate(api: ApiClient, workspaceId: string, id: string) {
  return parseResponse(
    emptySchema,
    await api.delete(`/api/workspaces/${workspaceId}/fixed-rates/${id}`),
  );
}
