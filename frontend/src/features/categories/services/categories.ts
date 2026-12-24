import { z } from "zod";
import { dateTimeSchema, emptySchema, idSchema, pageSchema, parseResponse } from "@/lib/apiSchemas";
import type { ApiClient } from "@/types/ApiClient";
import type { Category, CategoryType, CategoryFormValues } from "@/types/api/categories";

const categorySchema = z.object({
  id: idSchema,
  name: z.string(),
  type: z.enum(["income", "expense"]),
  icon: z.string(),
  parent_id: idSchema.nullable(),
  ai_description: z.string().nullable().default(null),
  created_at: dateTimeSchema,
  updated_at: dateTimeSchema.nullable(),
}) satisfies z.ZodType<Category>;

const categoryPageSchema = pageSchema(categorySchema);

export async function getCategories(
  api: ApiClient,
  workspaceId: string,
  type: CategoryType | undefined,
  signal: AbortSignal,
) {
  const categories: Category[] = [];
  const limit = 100;
  let total: number;
  do {
    const page = parseResponse(
      categoryPageSchema,
      await api.get(`/api/workspaces/${workspaceId}/categories`, {
        query: { type, limit, offset: categories.length },
        signal,
      }),
    );
    if (page.items.length === 0) break;
    categories.push(...page.items);
    total = page.total;
  } while (categories.length < total);
  return categories;
}

export async function createCategory(
  api: ApiClient,
  workspaceId: string,
  values: CategoryFormValues,
) {
  return parseResponse(
    categorySchema,
    await api.post(`/api/workspaces/${workspaceId}/categories`, values),
  );
}

export async function deleteCategory(api: ApiClient, workspaceId: string, id: string) {
  return parseResponse(
    emptySchema,
    await api.delete(`/api/workspaces/${workspaceId}/categories/${id}`),
  );
}

export async function updateCategory(
  api: ApiClient,
  workspaceId: string,
  { id, values }: { id: string; values: CategoryFormValues },
) {
  return parseResponse(
    categorySchema,
    await api.put(`/api/workspaces/${workspaceId}/categories/${id}`, values),
  );
}
