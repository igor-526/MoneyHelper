import { useMutation, useQueryClient } from "@tanstack/react-query";
import { categoriesQueryKey } from "./useCategories";
import { useApiClient } from "@/api";
import { updateCategory } from "@/features/categories/services/categories";
import { useCurrentWorkspaceId } from "@/features/workspaces/hooks/WorkspaceContext";
import type { CategoryFormValues } from "@/types/api/categories";

/** 400 по полям и 409 на дубль названия обрабатывает сама форма, поэтому глобальный toast отключён. */
export function useUpdateCategory() {
  const api = useApiClient();
  const queryClient = useQueryClient();
  const workspaceId = useCurrentWorkspaceId();
  return useMutation({
    mutationFn: (input: { id: string; values: CategoryFormValues }) =>
      updateCategory(api, workspaceId, input),
    meta: { silent: true },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: categoriesQueryKey(workspaceId) });
    },
  });
}
