import { z } from "zod";
import { expensePositionsSchema } from "./expensePositionSchemas";
import {
  dateTimeSchema,
  emptySchema,
  idSchema,
  moneySchema,
  pageSchema,
  parseResponse,
} from "@/lib/apiSchemas";
import { fileAttachmentSchema } from "@/features/files/services/files";
import { toTagQueryParams } from "@/lib/tagFilter";
import type { ApiClient } from "@/types/ApiClient";
import type { Page } from "@/types/Page";
import type { CategoryType } from "@/types/api/categories";
import type {
  Transaction,
  TopupFormValues,
  TransactionFormValues,
  BatchAction,
  OperationFilters,
  OperationPagination,
} from "@/types/api/transactions";

const operationSchema = z.object({
  id: idSchema,
  wallet_id: idSchema,
  category_id: idSchema,
  legs: z.array(z.object({ currency_id: idSchema, amount: moneySchema })),
  occurred_at: dateTimeSchema,
  exclude_from_analytics: z.boolean(),
  comment: z.string().nullable(),
  tags: z.array(z.string()).default([]),
  created_at: dateTimeSchema,
  updated_at: dateTimeSchema.nullable(),
  workspace_amount: moneySchema.nullable().default(null),
  files: z.array(fileAttachmentSchema).default([]),
});
const transactionSchema = operationSchema.extend({
  auto_topup_amount: moneySchema.nullable().default(null),
  positions: expensePositionsSchema,
}) satisfies z.ZodType<Transaction>;
const topupSchema = operationSchema.extend({
  linked_expense_id: idSchema.nullable().default(null),
}) satisfies z.ZodType<Transaction>;
const transactionPageSchema = pageSchema(transactionSchema) satisfies z.ZodType<Page<Transaction>>;
const topupPageSchema = pageSchema(topupSchema) satisfies z.ZodType<Page<Transaction>>;

export async function createTopup(api: ApiClient, workspaceId: string, values: TopupFormValues) {
  return parseResponse(
    topupSchema,
    await api.post(`/api/workspaces/${workspaceId}/topups`, values),
  );
}

export async function createTransaction(
  api: ApiClient,
  workspaceId: string,
  values: TransactionFormValues,
) {
  return parseResponse(
    transactionSchema,
    await api.post(`/api/workspaces/${workspaceId}/transactions`, values),
  );
}

export async function deleteTopup(api: ApiClient, workspaceId: string, id: string) {
  return parseResponse(
    emptySchema,
    await api.delete(`/api/workspaces/${workspaceId}/topups/${id}`),
  );
}

export async function deleteTransaction(api: ApiClient, workspaceId: string, id: string) {
  return parseResponse(
    emptySchema,
    await api.delete(`/api/workspaces/${workspaceId}/transactions/${id}`),
  );
}

export async function operationBatch(
  api: ApiClient,
  workspaceId: string,
  kind: CategoryType,
  action: BatchAction,
) {
  const resource = kind === "expense" ? "transactions" : "topups";
  if (action.kind === "move") {
    return parseResponse(
      emptySchema,
      await api.post(`/api/workspaces/${workspaceId}/${resource}/bulk/move`, {
        ids: action.ids,
        category_id: action.category_id,
      }),
    );
  }
  if (action.kind === "tags") {
    return parseResponse(
      emptySchema,
      await api.post(`/api/workspaces/${workspaceId}/${resource}/bulk/tags`, {
        ids: action.ids,
        tags: action.tags,
      }),
    );
  }
  return parseResponse(
    emptySchema,
    await api.post(`/api/workspaces/${workspaceId}/${resource}/bulk/delete`, {
      ids: action.ids,
    }),
  );
}

export async function getTopups(
  api: ApiClient,
  workspaceId: string,
  filters: OperationFilters,
  pagination: OperationPagination,
  signal: AbortSignal,
) {
  return parseResponse(
    topupPageSchema,
    await api.get(`/api/workspaces/${workspaceId}/topups`, {
      query: {
        wallet_ids: filters.walletIds?.join(","),
        category_ids: filters.categoryIds?.join(","),
        ...toTagQueryParams(filters),
        comment_query: filters.commentQuery || undefined,
        date_from: filters.dateFrom,
        date_to: filters.dateTo,
        limit: pagination.limit,
        offset: pagination.offset,
      },
      signal,
    }),
  );
}

export async function getTransactions(
  api: ApiClient,
  workspaceId: string,
  filters: OperationFilters,
  pagination: OperationPagination,
  signal: AbortSignal,
) {
  return parseResponse(
    transactionPageSchema,
    await api.get(`/api/workspaces/${workspaceId}/transactions`, {
      query: {
        wallet_ids: filters.walletIds?.join(","),
        category_ids: filters.categoryIds?.join(","),
        ...toTagQueryParams(filters),
        comment_query: filters.commentQuery || undefined,
        date_from: filters.dateFrom,
        date_to: filters.dateTo,
        limit: pagination.limit,
        offset: pagination.offset,
      },
      signal,
    }),
  );
}

export async function getTransaction(
  api: ApiClient,
  workspaceId: string,
  id: string | undefined,
  signal: AbortSignal,
) {
  return parseResponse(
    transactionSchema,
    await api.get(`/api/workspaces/${workspaceId}/transactions/${id}`, { signal }),
  );
}

export async function updateTopup(
  api: ApiClient,
  workspaceId: string,
  { id, values }: { id: string; values: TopupFormValues },
) {
  return parseResponse(
    topupSchema,
    await api.put(`/api/workspaces/${workspaceId}/topups/${id}`, values),
  );
}

export async function updateTransaction(
  api: ApiClient,
  workspaceId: string,
  { id, values }: { id: string; values: TransactionFormValues },
) {
  return parseResponse(
    transactionSchema,
    await api.put(`/api/workspaces/${workspaceId}/transactions/${id}`, values),
  );
}
