import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCurrentWorkspaceId } from "@/features/workspaces/WorkspaceContext";
import { ApiError, useApiClient } from "@/shared/api";
import { invalidateOperationCaches } from "../invalidateOperationCaches";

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
  items: ExpenseDraft[];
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
}

export interface ExpenseConfirmationBlock {
  id: string;
  occurred_at: string;
  wallet_amount: string;
  items: ExpenseDraft[];
}

export interface ExpenseSubmission {
  key: string;
  blocks: ExpenseConfirmationBlock[];
}

export interface ExpenseJob {
  job_id: string;
  status: "queued" | "running" | "succeeded" | "failed";
  error_code: string | null;
  wallet_id: string | null;
  wallet_amount: string | null;
  created_at: string;
}

interface ExpenseJobPage {
  items: ExpenseJob[];
  limit: number;
  offset: number;
  total: number;
}

const UPLOAD_TIMEOUT_MS = 120_000;
const POLL_INTERVAL_MS = 5_000;
export const JOB_PAGE_SIZE = 20;

function jobBase(workspaceId: string) {
  return `/api/workspaces/${workspaceId}/transactions/ai`;
}

export function expenseJobsKey(workspaceId: string) {
  return ["ai-expense-jobs", workspaceId];
}

export function useAiExpenseCapability(isExpense: boolean) {
  const workspaceId = useCurrentWorkspaceId();
  const api = useApiClient();
  return useQuery({
    queryKey: ["ai-expense-capability", workspaceId],
    queryFn: ({ signal }) =>
      api.get<{ enabled: boolean }>(`${jobBase(workspaceId)}/capability`, { signal }),
    enabled: isExpense,
  });
}

export function useExpenseJobs(page: number) {
  const workspaceId = useCurrentWorkspaceId();
  const api = useApiClient();
  return useQuery({
    queryKey: [...expenseJobsKey(workspaceId), page],
    queryFn: ({ signal }) =>
      api.get<ExpenseJobPage>(`${jobBase(workspaceId)}/jobs`, {
        signal,
        query: { limit: JOB_PAGE_SIZE, offset: (page - 1) * JOB_PAGE_SIZE },
      }),
    placeholderData: keepPreviousData,
    retry: false,
    meta: { silent: true },
    refetchIntervalInBackground: true,
    refetchInterval: ({ state }) => {
      if (isDefinitiveSubmissionError(state.error)) return false;
      return state.error ||
        state.data?.items.some(({ status }) => status === "queued" || status === "running")
        ? POLL_INTERVAL_MS
        : false;
    },
  });
}

export function useCreateExpenseJob() {
  const workspaceId = useCurrentWorkspaceId();
  const queryClient = useQueryClient();
  const api = useApiClient();
  return useMutation({
    gcTime: 0,
    mutationFn: async ({ key, body }: { key: string; body: ExpensePreviewRequest }) => {
      try {
        return await api.post<{ job_id: string }>(`${jobBase(workspaceId)}/preview`, body, {
          headers: { "Idempotency-Key": key },
          timeoutMs: UPLOAD_TIMEOUT_MS,
        });
      } catch (error) {
        if (error instanceof ApiError && error.status === 413) {
          throw new ApiError({
            kind: "validation",
            status: 413,
            detail: error.detail ?? "Изображения превышают допустимый размер",
          });
        }
        throw error;
      }
    },
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: expenseJobsKey(workspaceId) });
    },
  });
}

export function useExpenseJobResult(
  jobId: string,
  enabled: boolean,
  receive: (result: ExpensePreview) => void,
) {
  const workspaceId = useCurrentWorkspaceId();
  const api = useApiClient();
  return useQuery({
    queryKey: ["ai-expense-job-result", workspaceId, jobId],
    queryFn: async ({ signal }) => {
      const result = await api.get<ExpensePreview>(`${jobBase(workspaceId)}/jobs/${jobId}/result`, {
        signal,
      });
      if (!signal.aborted) receive(result);
      return result;
    },
    enabled,
    gcTime: 0,
    retry: false,
    refetchOnReconnect: false,
    meta: { silent: true },
  });
}

export function useDeleteExpenseJob() {
  const workspaceId = useCurrentWorkspaceId();
  const queryClient = useQueryClient();
  const api = useApiClient();
  return useMutation({
    mutationFn: (jobId: string) => api.delete<void>(`${jobBase(workspaceId)}/jobs/${jobId}`),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: expenseJobsKey(workspaceId) });
    },
  });
}

export function useExpenseSubmission(jobId: string) {
  const workspaceId = useCurrentWorkspaceId();
  const queryClient = useQueryClient();
  const api = useApiClient();
  return useMutation({
    gcTime: 0,
    mutationFn: ({ key, blocks }: ExpenseSubmission) =>
      api.post<{ ids: string[] }>(
        `${jobBase(workspaceId)}/jobs/${jobId}/confirm`,
        { blocks },
        {
          headers: { "Idempotency-Key": key },
        },
      ),
    onSuccess: () => {
      invalidateOperationCaches(queryClient, workspaceId);
      void queryClient.invalidateQueries({ queryKey: expenseJobsKey(workspaceId) });
    },
  });
}

export function isDefinitiveSubmissionError(error: unknown) {
  return (
    error instanceof ApiError && [400, 401, 403, 404, 409, 413, 422].includes(error.status ?? 0)
  );
}
