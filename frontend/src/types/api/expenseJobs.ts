import type { ExpensePositionInput, ExpensePreviewPosition } from "./expensePositions";

export interface ExpenseDraft {
  category_id: string;
  amount: string;
  auto_topup_amount?: string | null;
  comment: string | null;
}

export interface ExpensePreviewBlock {
  id: string;
  occurred_at: string | null;
  currency: string;
  receipt_total: string;
  items: (ExpenseDraft & { positions: ExpensePreviewPosition[] })[];
  needs_wallet_amount: boolean;
}

export interface ExpensePreview {
  wallet_id: string;
  wallet_amount: string | null;
  auto_topup_amount: string | null;
  auto_topup_currency: string | null;
  currency: string;
  blocks: ExpensePreviewBlock[];
  warnings: string[];
}

export interface ExpensePreviewRequest {
  wallet_id: string;
  file_ids: string[];
  category_ids: string[];
  wallet_amount?: string;
  auto_topup_amount?: string;
  comment?: string;
}

export interface QrReceipt {
  receipt_at: string;
  receipt_total: string;
  currency: "RUB";
  fn: string;
  i: string;
  fp: string;
  n: 1;
}

export interface QrExpensePreviewRequest {
  qrraw: string;
  wallet_id: string;
  category_ids?: string[];
  wallet_amount?: string;
  comment?: string;
}

export interface ExpenseConfirmationBlock {
  id: string;
  occurred_at: string;
  wallet_amount: string;
  items: (ExpenseDraft & { positions?: ExpensePositionInput[] })[];
}

export interface ExpenseSubmission {
  key: string;
  blocks: ExpenseConfirmationBlock[];
}

export type ExpensePreviewJobError =
  | "no_prices"
  | "no_receipt"
  | "invalid_response"
  | "provider_error"
  | "timeout"
  | "interrupted"
  | "unavailable"
  | "qr_pending"
  | "qr_rate_limit"
  | "qr_rejected"
  | "qr_invalid";

export interface ExpenseJob {
  job_id: string;
  job_type: "photo" | "qr";
  status: "queued" | "running" | "succeeded" | "failed";
  error_code: string | null;
  wallet_id: string | null;
  wallet_amount: string | null;
  comment: string | null;
  refine_error_code: string | null;
  created_at: string;
}

export interface ExpenseJobPage {
  items: ExpenseJob[];
  limit: number;
  offset: number;
  total: number;
}
