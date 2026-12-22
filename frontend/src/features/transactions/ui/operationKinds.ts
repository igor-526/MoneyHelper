import type { UseQueryResult } from "@tanstack/react-query";
import { type ComponentType, createElement } from "react";
import { OperationsTab } from "./OperationsTab";
import { TopupForm } from "./TopupForm";
import { TransactionForm } from "./TransactionForm";
import { useTopups } from "@/features/transactions/hooks/useTopups";
import { useTransactions } from "@/features/transactions/hooks/useTransactions";
import type { OperationFiltersState } from "@/lib/transactions/operationFilters";
import type { Page } from "@/types/Page";
import type { CategoryType } from "@/types/api/categories";
import type { Transaction, OperationFilters, OperationPagination } from "@/types/api/transactions";

export interface OperationFormProps {
  open: boolean;
  onClose: () => void;
  /** `undefined` — форма создания; заданная операция — форма редактирования. */
  transaction?: Transaction;
}

/** Настройки вкладки пополнений или расходов: общий `OperationsTab` для обеих. */
export interface TransactionKind {
  categoryType: CategoryType;
  emptyTitle: string;
  useList: (
    filters: OperationFilters,
    pagination: OperationPagination,
  ) => UseQueryResult<Page<Transaction>>;
  Form: ComponentType<OperationFormProps>;
}

export const TOPUP_KIND: TransactionKind = {
  categoryType: "income",
  emptyTitle: "Пополнений пока нет",
  useList: useTopups,
  Form: TopupForm,
};

export const EXPENSE_KIND: TransactionKind = {
  categoryType: "expense",
  emptyTitle: "Расходов пока нет",
  useList: useTransactions,
  Form: TransactionForm,
};

export interface OperationPanelProps {
  filters: OperationFiltersState;
  page: number;
  onPageChange: (page: number) => void;
}

/** Вид операции — одна вкладка страницы «Операции». Новый вид — новая строка таблицы `OPERATION_KINDS`. */
export interface OperationKind {
  key: string;
  label: string;
  categoryType: CategoryType;
  Panel: ComponentType<OperationPanelProps>;
}

function transactionPanel(kind: TransactionKind): OperationKind["Panel"] {
  return function TransactionPanel({ filters, page, onPageChange }) {
    return createElement(OperationsTab, { kind, filters, page, onPageChange });
  };
}

export const OPERATION_KINDS: readonly OperationKind[] = [
  {
    key: "expense",
    label: "Расход",
    categoryType: EXPENSE_KIND.categoryType,
    Panel: transactionPanel(EXPENSE_KIND),
  },
  {
    key: "topup",
    label: "Пополнение",
    categoryType: TOPUP_KIND.categoryType,
    Panel: transactionPanel(TOPUP_KIND),
  },
];

export const DEFAULT_OPERATION_KIND = OPERATION_KINDS[0]!;

export function findOperationKind(key: string | null): OperationKind {
  return OPERATION_KINDS.find((kind) => kind.key === key) ?? DEFAULT_OPERATION_KIND;
}
