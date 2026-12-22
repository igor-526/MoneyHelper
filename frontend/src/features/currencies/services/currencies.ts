import { z } from "zod";
import { idSchema, pageSchema, parseResponse } from "@/lib/apiSchemas";
import { mapCurrency } from "./mapCurrency";
import type { ApiClient } from "@/types/ApiClient";
import type { CurrencyDto } from "@/types/api/currencies";

const currencySchema = z.object({
  id: idSchema,
  code: z.string(),
  name: z.string(),
  decimal_places: z.int().nonnegative(),
}) satisfies z.ZodType<CurrencyDto>;

const currencyPageSchema = pageSchema(currencySchema);

export async function getCurrencies(api: ApiClient, signal: AbortSignal) {
  const page = parseResponse(
    currencyPageSchema,
    await api.get("/api/currencies", {
      query: { limit: 100, offset: 0 },
      signal,
    }),
  );
  return page.items.map(mapCurrency);
}
