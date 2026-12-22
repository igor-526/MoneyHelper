import { z } from "zod";
import { idSchema, parseResponse } from "@/lib/apiSchemas";
import type { ApiClient } from "@/types/ApiClient";
import type { FileAttachment } from "@/types/api/files";

export const fileAttachmentSchema = z.object({
  id: idSchema,
  filename: z.string(),
  content_type: z.string(),
  size_bytes: z.int().nonnegative(),
  url: z.string(),
  is_image: z.boolean(),
}) satisfies z.ZodType<FileAttachment>;

const UPLOAD_TIMEOUT_MS = 60_000;

export async function uploadFile(api: ApiClient, workspaceId: string, file: File) {
  const formData = new FormData();
  formData.append("file", file);
  return parseResponse(
    fileAttachmentSchema,
    await api.post(`/api/workspaces/${workspaceId}/files`, formData, {
      timeoutMs: UPLOAD_TIMEOUT_MS,
    }),
  );
}
