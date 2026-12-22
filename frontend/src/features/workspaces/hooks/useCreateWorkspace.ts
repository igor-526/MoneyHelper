import { useMutation, useQueryClient } from "@tanstack/react-query";
import { WORKSPACES_QUERY_KEY } from "./useWorkspaces";
import { useApiClient } from "@/api";
import { createWorkspace } from "@/features/workspaces/services/workspaces";
import type { WorkspaceFormValues } from "@/types/api/workspaces";

/** 400 по полям обрабатывает сама форма (`applyFieldErrors`), поэтому глобальный toast отключён. */
export function useCreateWorkspace() {
  const api = useApiClient();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (values: WorkspaceFormValues) => createWorkspace(api, values),
    meta: { silent: true },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: WORKSPACES_QUERY_KEY });
    },
  });
}
