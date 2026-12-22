import { z } from "zod";
import { parseResponse } from "@/lib/apiSchemas";
import type { ApiClient } from "@/types/ApiClient";
import type { CategoryType } from "@/types/api/categories";
import type { TagsResponse } from "@/types/api/tags";

const tagsSchema = z.object({ items: z.array(z.string()) }) satisfies z.ZodType<TagsResponse>;

export async function getTags(
  api: ApiClient,
  workspaceId: string,
  type: CategoryType | undefined,
  signal: AbortSignal,
) {
  const response = parseResponse(
    tagsSchema,
    await api.get(`/api/workspaces/${workspaceId}/tags`, {
      query: type ? { type } : undefined,
      signal,
    }),
  );
  return response.items;
}
