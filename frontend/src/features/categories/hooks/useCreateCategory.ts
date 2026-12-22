import { useMutation, useQueryClient } from "@tanstack/react-query";
import { categoriesQueryKey } from "./useCategories";
import { useApiClient } from "@/api";
import { createCategory } from "@/features/categories/services/categories";
import { useCurrentWorkspaceId } from "@/features/workspaces/hooks/WorkspaceContext";
import type { CategoryFormValues } from "@/types/api/categories";

/** 400 по полям и 409 на дубль названия обрабатывает сама форма, поэтому глобальный toast отключён. */
export function useCreateCategory() {
  const api = useApiClient();
  const queryClient = useQueryClient();
  const workspaceId = useCurrentWorkspaceId();
  return useMutation({
    mutationFn: (values: CategoryFormValues) => createCategory(api, workspaceId, values),
    meta: { silent: true },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: categoriesQueryKey(workspaceId) });
    },
  });
}
