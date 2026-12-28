import { z } from "zod";
import {
  MAX_EXPENSE_POSITIONS,
  POSITION_NAME_LIMIT,
  POSITION_UNIT_LIMIT,
} from "@/lib/transactions/expensePositions";
import type { ExpensePosition, ExpensePreviewPosition } from "@/types/api/expensePositions";

const amountSchema = z.string().regex(/^\d{1,16}(?:\.\d{1,8})?$/);
const quantitySchema = amountSchema.refine((value) => /[1-9]/.test(value));
const nameSchema = z
  .string()
  .refine((value) => value.length > 0 && [...value].length <= POSITION_NAME_LIMIT);
const unitSchema = z
  .string()
  .refine((value) => [...value].length <= POSITION_UNIT_LIMIT)
  .nullable();

const expensePositionSchema = z.object({
  id: z.uuid(),
  name: nameSchema.refine((value) => Boolean(value.trim())),
  quantity: quantitySchema,
  unit: unitSchema,
  amount: amountSchema,
}) satisfies z.ZodType<ExpensePosition>;

const expensePreviewPositionSchema = z.object({
  name: nameSchema,
  quantity: quantitySchema.nullable(),
  unit: unitSchema,
  quantity_hint: z
    .string()
    .refine((value) => [...value].length <= POSITION_UNIT_LIMIT)
    .nullable(),
  amount: amountSchema.nullable(),
  source_amount: amountSchema,
}) satisfies z.ZodType<ExpensePreviewPosition>;

export const expensePositionsSchema = z.array(expensePositionSchema).max(MAX_EXPENSE_POSITIONS);
export const expensePreviewPositionsSchema = z
  .array(expensePreviewPositionSchema)
  .max(MAX_EXPENSE_POSITIONS);
