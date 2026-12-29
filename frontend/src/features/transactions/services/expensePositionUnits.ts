import { z } from "zod";
import { parseResponse } from "@/lib/apiSchemas";
import type { ApiClient } from "@/types/ApiClient";
import type { ExpensePositionUnit } from "@/types/api/expensePositions";

const unitSchema = z.object({
  code: z.string().min(1),
  label: z.string().min(1),
  aliases: z.array(z.string()),
  base_code: z.string().min(1),
  factor: z
    .string()
    .regex(/^\d+(?:\.\d+)?$/)
    .refine((value) => /[1-9]/.test(value)),
}) satisfies z.ZodType<ExpensePositionUnit>;

const unitsSchema = z.array(unitSchema).refine((units) => {
  const codes = new Set(units.map(({ code }) => code));
  return codes.size === units.length && units.every(({ base_code }) => codes.has(base_code));
});

export async function getExpensePositionUnits(api: ApiClient, signal: AbortSignal) {
  return parseResponse(unitsSchema, await api.get("/api/expense-position-units", { signal }));
}
