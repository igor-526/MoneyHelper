import { formatAmount, normalizeMoneyAmount } from "@/lib/moneyInput";
import type {
  ExpensePosition,
  ExpensePositionInput,
  ExpensePreviewPosition,
} from "@/types/api/expensePositions";
import type { FieldErrors } from "@/types/ApiError";

export const MAX_EXPENSE_POSITIONS = 15_000;
export const POSITION_NAME_LIMIT = 300;
export const POSITION_UNIT_LIMIT = 40;
export const POSITION_QUANTITY_PLACES = 8;

export interface PositionDraft {
  key: string;
  id?: string;
  name: string;
  quantity: string;
  unit: string;
  amount: string;
  quantityHint?: string;
  amountHint?: { amount: string; currency: string };
}

type PositionField = "name" | "quantity" | "unit" | "amount";
type RowErrors = Partial<Record<PositionField | "row", string[]>>;

export interface PositionErrors {
  rows: Record<string, RowErrors>;
  list?: string[];
}

export function emptyPosition(key: string): PositionDraft {
  return { key, name: "", quantity: "", unit: "", amount: "" };
}

export function savedPositionToDraft(position: ExpensePosition): PositionDraft {
  return {
    ...position,
    key: position.id,
    unit: position.unit ?? "",
    quantity: formatAmount(position.quantity, 0),
  };
}

export function previewPositionToDraft(
  position: ExpensePreviewPosition,
  key: string,
  currency: string,
): PositionDraft {
  return {
    key,
    name: position.name,
    quantity: formatAmount(position.quantity ?? "", 0),
    unit: position.unit ?? "",
    amount: position.amount ?? "",
    quantityHint: position.quantity_hint ?? undefined,
    amountHint: position.amount === null ? { amount: position.source_amount, currency } : undefined,
  };
}

export function changePositionCurrency(
  rows: PositionDraft[],
  previousCurrency: string | undefined,
): PositionDraft[] {
  return rows.map((row) =>
    row.amount
      ? {
          ...row,
          amount: "",
          amountHint: previousCurrency
            ? { amount: row.amount, currency: previousCurrency }
            : undefined,
        }
      : row,
  );
}

function validDecimal(value: string, places: number): boolean {
  if (!/^\d+(\.\d*)?$/.test(value)) return false;
  const [whole = "", fraction = ""] = value.split(".");
  return whole.replace(/^0+/, "").length <= 16 && fraction.length <= places;
}

function normalizedDecimal(value: string): string {
  const normalized = normalizeMoneyAmount(value.trim()) ?? value.trim();
  return normalized.startsWith(".") ? `0${normalized}` : normalized;
}

export function buildPositions(rows: PositionDraft[], decimalPlaces: number) {
  const positions: ExpensePositionInput[] = [];
  const submittedKeys: string[] = [];
  const errors: PositionErrors = { rows: {} };
  const places = Math.min(decimalPlaces, 8);

  for (const row of rows) {
    const name = row.name.trim();
    const unit = row.unit.trim();
    const quantity = normalizedDecimal(row.quantity);
    const amount = normalizedDecimal(row.amount);
    if (!row.id && !name && !unit && !quantity && !amount && !row.quantityHint && !row.amountHint)
      continue;

    const rowErrors: RowErrors = {};
    if (!name) rowErrors.name = ["Введите наименование"];
    else if ([...name].length > POSITION_NAME_LIMIT)
      rowErrors.name = [`Введите не более ${POSITION_NAME_LIMIT} символов`];
    if ([...unit].length > POSITION_UNIT_LIMIT)
      rowErrors.unit = [`Введите не более ${POSITION_UNIT_LIMIT} символов`];
    if (!validDecimal(quantity, POSITION_QUANTITY_PLACES) || !/[1-9]/.test(quantity))
      rowErrors.quantity = ["Введите положительное количество, до 8 знаков после запятой"];
    if (!validDecimal(amount, places))
      rowErrors.amount = [
        places ? `Введите сумму, до ${places} знаков после запятой` : "Введите целую сумму",
      ];

    if (Object.keys(rowErrors).length) {
      errors.rows[row.key] = rowErrors;
      continue;
    }
    submittedKeys.push(row.key);
    positions.push({
      ...(row.id ? { id: row.id } : {}),
      name,
      quantity: quantity.replace(/\.$/, ""),
      unit: unit || null,
      amount: amount.replace(/\.$/, ""),
    });
  }

  if (positions.length > MAX_EXPENSE_POSITIONS)
    errors.list = [`Допустимо не более ${MAX_EXPENSE_POSITIONS.toLocaleString("ru-RU")} позиций`];
  return {
    positions,
    submittedKeys,
    errors: errors.list || Object.keys(errors.rows).length ? errors : undefined,
  };
}

export function collectPositionErrors(
  fields: FieldErrors,
  prefix: string,
  submittedKeys: string[],
) {
  const errors: PositionErrors = { rows: {} };
  const handled: string[] = [];
  for (const [field, messages] of Object.entries(fields)) {
    if (field === prefix) {
      errors.list = messages;
      handled.push(field);
      continue;
    }
    if (!field.startsWith(`${prefix}.`)) continue;
    const match = field
      .slice(prefix.length + 1)
      .match(/^(\d+)(?:\.(name|quantity|unit|amount|id))?$/);
    if (!match) continue;
    const key = submittedKeys[Number(match[1])];
    if (!key) continue;
    const positionField = match[2] === "id" || !match[2] ? "row" : (match[2] as PositionField);
    const rowErrors = (errors.rows[key] ??= {});
    rowErrors[positionField] = [...(rowErrors[positionField] ?? []), ...messages];
    handled.push(field);
  }
  return { errors: handled.length ? errors : undefined, handled };
}
