import { z } from "zod";
import { dateTimeSchema, emptySchema, idSchema, pageSchema, parseResponse } from "@/lib/apiSchemas";
import type { ApiClient } from "@/types/ApiClient";
import type { Workspace, WorkspaceFormValues } from "@/types/api/workspaces";

const workspaceSchema = z.object({
  id: idSchema,
  name: z.string(),
  currency_id: idSchema,
  created_at: dateTimeSchema,
  updated_at: dateTimeSchema.nullable(),
}) satisfies z.ZodType<Workspace>;

const workspacePageSchema = pageSchema(workspaceSchema);

export async function createWorkspace(api: ApiClient, values: WorkspaceFormValues) {
  return parseResponse(workspaceSchema, await api.post("/api/workspaces", values));
}

export async function deleteWorkspace(api: ApiClient, id: string) {
  return parseResponse(emptySchema, await api.delete(`/api/workspaces/${id}`));
}

export async function renameWorkspace(
  api: ApiClient,
  { id, values }: { id: string; values: WorkspaceFormValues },
) {
  return parseResponse(workspaceSchema, await api.put(`/api/workspaces/${id}`, values));
}

export async function getWorkspaces(api: ApiClient, signal: AbortSignal) {
  const page = parseResponse(
    workspacePageSchema,
    await api.get("/api/workspaces", {
      query: { limit: 100, offset: 0 },
      signal,
    }),
  );
  return page.items;
}
