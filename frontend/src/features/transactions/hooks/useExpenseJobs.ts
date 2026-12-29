import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { invalidateOperationCaches } from "./invalidateOperationCaches";
import { ApiError, useApiClient } from "@/api";
import {
  getAiExpenseCapability,
  getExpenseJobs,
  createExpenseJob,
  getExpenseJob,
  getExpenseJobResult,
  refineExpenseJob,
  deleteExpenseJob,
  expenseSubmission,
  validateQrReceipt,
  createQrExpenseJob,
  retryQrExpenseJob,
} from "@/features/transactions/services/expenseJobs";
import { useCurrentWorkspaceId } from "@/features/workspaces/hooks/WorkspaceContext";
import type {
  ExpenseJob,
  ExpensePreview,
  ExpensePreviewRequest,
  ExpenseSubmission,
  QrExpensePreviewRequest,
} from "@/types/api/expenseJobs";

const POLL_INTERVAL_MS = 5_000;

export function expenseJobsKey(workspaceId: string) {
  return ["ai-expense-jobs", workspaceId];
}

export function useAiExpenseCapability(isExpense: boolean) {
  const workspaceId = useCurrentWorkspaceId();
  const api = useApiClient();
  return useQuery({
    queryKey: ["ai-expense-capability", workspaceId],
    queryFn: ({ signal }) => getAiExpenseCapability(api, workspaceId, signal),
    enabled: isExpense,
  });
}

export function useExpenseJobs(page: number) {
  const workspaceId = useCurrentWorkspaceId();
  const api = useApiClient();
  return useQuery({
    queryKey: [...expenseJobsKey(workspaceId), page],
    queryFn: ({ signal }) => getExpenseJobs(api, workspaceId, page, signal),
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
    mutationFn: (input: { key: string; body: ExpensePreviewRequest }) =>
      createExpenseJob(api, workspaceId, input),
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: expenseJobsKey(workspaceId) });
    },
  });
}

export function useExpenseJobResult(
  jobId: string,
  enabled: boolean,
  receive: (result: ExpensePreview) => void,
  onError: () => void,
) {
  const workspaceId = useCurrentWorkspaceId();
  const api = useApiClient();
  return useQuery({
    queryKey: ["ai-expense-job-result", workspaceId, jobId],
    queryFn: async ({ signal }) => {
      try {
        const result = await getExpenseJobResult(api, workspaceId, jobId, signal);
        if (!signal.aborted) receive(result);
        return result;
      } catch (error) {
        if (!signal.aborted) onError();
        throw error;
      }
    },
    enabled,
    gcTime: 0,
    retry: false,
    refetchOnReconnect: false,
    meta: { silent: true },
  });
}

export function useRefineExpenseJob(jobId: string) {
  const workspaceId = useCurrentWorkspaceId();
  const api = useApiClient();
  return useMutation({
    gcTime: 0,
    mutationFn: (comment: string) => refineExpenseJob(api, workspaceId, jobId, comment),
  });
}

export function useExpenseJobState(
  jobId: string,
  enabled: boolean,
  receive: (job: ExpenseJob) => void,
  onError: () => void,
) {
  const workspaceId = useCurrentWorkspaceId();
  const api = useApiClient();
  return useQuery({
    queryKey: ["ai-expense-job-state", workspaceId, jobId],
    queryFn: async ({ signal }) => {
      try {
        const job = await getExpenseJob(api, workspaceId, jobId, signal);
        if (!signal.aborted) receive(job);
        return job;
      } catch (error) {
        if (!signal.aborted) onError();
        throw error;
      }
    },
    enabled,
    gcTime: 0,
    retry: false,
    meta: { silent: true },
    refetchInterval: POLL_INTERVAL_MS,
    refetchIntervalInBackground: true,
  });
}

export function useDeleteExpenseJob() {
  const workspaceId = useCurrentWorkspaceId();
  const queryClient = useQueryClient();
  const api = useApiClient();
  return useMutation({
    mutationFn: (jobId: string) => deleteExpenseJob(api, workspaceId, jobId),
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
    mutationFn: (input: ExpenseSubmission) => expenseSubmission(api, workspaceId, jobId, input),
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

export function useValidateQrReceipt() {
  const workspaceId = useCurrentWorkspaceId();
  const api = useApiClient();
  return useMutation({
    gcTime: 0,
    meta: { silent: true },
    mutationFn: ({ qrraw, signal }: { qrraw: string; signal: AbortSignal }) =>
      validateQrReceipt(api, workspaceId, qrraw, signal),
  });
}

export function useCreateQrExpenseJob() {
  const workspaceId = useCurrentWorkspaceId();
  const queryClient = useQueryClient();
  const api = useApiClient();
  return useMutation({
    gcTime: 0,
    mutationFn: (input: { key: string; body: QrExpensePreviewRequest }) =>
      createQrExpenseJob(api, workspaceId, input),
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: expenseJobsKey(workspaceId) });
    },
  });
}

export function useRetryQrExpenseJob() {
  const workspaceId = useCurrentWorkspaceId();
  const queryClient = useQueryClient();
  const api = useApiClient();
  return useMutation({
    mutationFn: (jobId: string) => retryQrExpenseJob(api, workspaceId, jobId),
    onSettled: () => queryClient.invalidateQueries({ queryKey: expenseJobsKey(workspaceId) }),
  });
}
