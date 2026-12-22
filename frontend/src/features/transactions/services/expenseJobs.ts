import { z } from "zod";
import {
  dateTimeSchema,
  emptySchema,
  idSchema,
  moneySchema,
  pageSchema,
  parseResponse,
} from "@/lib/apiSchemas";
import { ApiError } from "@/api";
import type { ApiClient } from "@/types/ApiClient";
import type {
  ExpensePreview,
  ExpensePreviewRequest,
  ExpenseSubmission,
  ExpenseJobPage,
} from "@/types/api/expenseJobs";

const capabilitySchema = z.object({ enabled: z.boolean() }) satisfies z.ZodType<{
  enabled: boolean;
}>;
const createdSchema = z.object({ job_id: idSchema }) satisfies z.ZodType<{ job_id: string }>;
const submissionSchema = z.object({ ids: z.array(idSchema) }) satisfies z.ZodType<{
  ids: string[];
}>;
const jobPageSchema = pageSchema(
  createdSchema.extend({
    status: z.enum(["queued", "running", "succeeded", "failed"]),
    error_code: z.enum(["timeout", "unavailable", "interrupted"]).nullable().default(null),
    wallet_id: idSchema.nullable(),
    wallet_amount: moneySchema.nullable(),
    created_at: dateTimeSchema,
  }),
) satisfies z.ZodType<ExpenseJobPage>;

const draftSchema = z.object({
  category_id: idSchema,
  amount: moneySchema,
  auto_topup_amount: moneySchema.nullable().default(null),
  comment: z.string().nullable().default(null),
});
const blockSchema = z.object({
  id: idSchema,
  occurred_at: z.iso.date().nullable(),
  currency: z.string(),
  receipt_total: moneySchema,
  items: z.array(draftSchema),
  needs_wallet_amount: z.boolean(),
});
const previewSchema = z.object({
  wallet_id: idSchema,
  wallet_amount: moneySchema.nullable(),
  auto_topup_amount: moneySchema.nullable().default(null),
  auto_topup_currency: z.string().nullable().default(null),
  currency: z.string(),
  blocks: z.array(blockSchema),
  warnings: z.array(z.string()),
}) satisfies z.ZodType<ExpensePreview>;

function jobBase(workspaceId: string) {
  return `/api/workspaces/${workspaceId}/transactions/ai`;
}

export const JOB_PAGE_SIZE = 20;

const UPLOAD_TIMEOUT_MS = 120_000;

export async function getAiExpenseCapability(
  api: ApiClient,
  workspaceId: string,
  signal: AbortSignal,
) {
  return parseResponse(
    capabilitySchema,
    await api.get(`${jobBase(workspaceId)}/capability`, { signal }),
  );
}

export async function getExpenseJobs(
  api: ApiClient,
  workspaceId: string,
  page: number,
  signal: AbortSignal,
) {
  return parseResponse(
    jobPageSchema,
    await api.get(`${jobBase(workspaceId)}/jobs`, {
      signal,
      query: { limit: JOB_PAGE_SIZE, offset: (page - 1) * JOB_PAGE_SIZE },
    }),
  );
}

export async function createExpenseJob(
  api: ApiClient,
  workspaceId: string,
  { key, body }: { key: string; body: ExpensePreviewRequest },
) {
  try {
    return parseResponse(
      createdSchema,
      await api.post(`${jobBase(workspaceId)}/preview`, body, {
        headers: { "Idempotency-Key": key },
        timeoutMs: UPLOAD_TIMEOUT_MS,
      }),
    );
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
}

export async function getExpenseJobResult(
  api: ApiClient,
  workspaceId: string,
  jobId: string,
  signal: AbortSignal,
) {
  return parseResponse(
    previewSchema,
    await api.get(`${jobBase(workspaceId)}/jobs/${jobId}/result`, {
      signal,
    }),
  );
}

export async function deleteExpenseJob(api: ApiClient, workspaceId: string, jobId: string) {
  return parseResponse(emptySchema, await api.delete(`${jobBase(workspaceId)}/jobs/${jobId}`));
}

export async function expenseSubmission(
  api: ApiClient,
  workspaceId: string,
  jobId: string,
  { key, blocks }: ExpenseSubmission,
) {
  return parseResponse(
    submissionSchema,
    await api.post(
      `${jobBase(workspaceId)}/jobs/${jobId}/confirm`,
      { blocks },
      {
        headers: { "Idempotency-Key": key },
      },
    ),
  );
}
