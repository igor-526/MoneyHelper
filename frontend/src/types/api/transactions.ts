import type { ExpensePosition, ExpensePositionInput } from "./expensePositions";
import type { FileAttachment } from "./files";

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
  positions?: ExpensePosition[];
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
  positions?: ExpensePositionInput[];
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

export type BatchAction =
  | { kind: "delete"; ids: string[] }
  | { kind: "move"; ids: string[]; category_id: string }
  | { kind: "tags"; ids: string[]; tags: string[] };

/** Фильтры списков расходов и пополнений; тип задаётся самим списком. */
export interface OperationFilters {
  walletIds?: string[];
  categoryIds?: string[];
  tags?: string[];
  untagged?: boolean;
  commentQuery?: string;
  dateFrom?: string; // ISO, начало выбранного дня
  dateTo?: string; // ISO, конец выбранного дня
}

export interface OperationPagination {
  offset: number;
  limit: number;
}
