export interface ExpensePositionInput {
  id?: string;
  name: string;
  quantity: string;
  unit?: string | null;
  amount: string;
}

export interface ExpensePosition extends ExpensePositionInput {
  id: string;
  unit: string | null;
}

export interface ExpensePreviewPosition {
  name: string;
  quantity: string | null;
  unit: string | null;
  quantity_hint: string | null;
  amount: string | null;
  source_amount: string;
}

export interface ExpensePositionUnit {
  code: string;
  label: string;
  aliases: string[];
  base_code: string;
  factor: string;
}
