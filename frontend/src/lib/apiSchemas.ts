import { z } from "zod";
import { ApiError } from "@/api/ApiError";

export const idSchema = z.string().regex(/^\S+$/);
export const dateTimeSchema = z.iso.datetime({ offset: true, local: true });
export const emptySchema = z.undefined();
export const moneySchema = z.string().regex(/^-?\d+(?:\.\d{1,8})?$/);
export const rateSchema = z.string().regex(/^-?\d+(?:\.\d{1,10})?$/);

export function pageSchema<Item extends z.ZodType>(item: Item) {
  return z.object({
    items: z.array(item),
    total: z.int().nonnegative(),
    limit: z.int().positive(),
    offset: z.int().nonnegative(),
  });
}

export function parseResponse<Schema extends z.ZodType>(
  schema: Schema,
  data: unknown,
): z.output<Schema> {
  const result = schema.safeParse(data);
  if (!result.success) throw new ApiError({ kind: "unknown", status: null });
  return result.data;
}
