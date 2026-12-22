import { useMutation, useQueryClient } from "@tanstack/react-query";
import { categoriesQueryKey } from "./useCategories";
import { useApiClient } from "@/api";
import { deleteCategory } from "@/features/categories/services/categories";
import { useCurrentWorkspaceId } from "@/features/workspaces/hooks/WorkspaceContext";

/**
 * Без `meta: { silent: true }` и без `onError`: единственная специфичная ошибка удаления — 409
 * «есть операции», её уже показывает `MESSAGE_BUILDERS.conflict` глобального обработчика (design.md).
 */
export function useDeleteCategory() {
  const api = useApiClient();
  const queryClient = useQueryClient();
  const workspaceId = useCurrentWorkspaceId();
  return useMutation({
    mutationFn: (id: string) => deleteCategory(api, workspaceId, id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: categoriesQueryKey(workspaceId) });
    },
  });
}
