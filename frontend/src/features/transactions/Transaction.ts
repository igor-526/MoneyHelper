import type { FileAttachment } from "@/features/files/FileAttachment";

/** Форма элемента `legs` ответа backend (`TransactionLegOut`). */
export interface TransactionLeg {
  currency_id: string;
  amount: string;
}

/**
 * Форма ответа backend (`TransactionOut`) — без camelCase-маппинга. Общая для расхода (`/transactions`, одна нога
 * в валюте кошелька) и пополнения (`/topups`, одна или две ноги: валюта воркспейса и валюта кошелька).
 */
export interface Transaction {
  id: string;
  wallet_id: string;
  category_id: string;
  legs: TransactionLeg[];
  occurred_at: string;
  exclude_from_analytics?: boolean;
  comment: string | null;
  tags: string[];
  created_at: string;
  updated_at: string | null;
  workspace_amount?: string | null;
  auto_topup_amount?: string | null;
  linked_expense_id?: string | null;
  files?: FileAttachment[];
}

/** Тело запроса расхода `TransactionCreate`/`TransactionUpdate`: валюта — валюта кошелька, не передаётся. */
export interface TransactionFormValues {
  wallet_id: string;
  category_id: string;
  amount: string;
  auto_topup_amount?: string | null;
  occurred_at?: string;
  exclude_from_analytics?: boolean;
  comment?: string;
  tags?: string[];
  file_ids?: string[];
}

/** Тело запроса `TopupCreate`/`TopupUpdate`: ноги — валюта воркспейса и валюта кошелька (одна, если совпадают). */
export interface TopupFormValues {
  wallet_id: string;
  category_id: string;
  legs: TransactionLeg[];
  occurred_at?: string;
  exclude_from_analytics?: boolean;
  comment?: string;
  tags?: string[];
  file_ids?: string[];
}
