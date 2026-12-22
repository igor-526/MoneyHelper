import { useMutation, useQueryClient } from "@tanstack/react-query";
import { WORKSPACES_QUERY_KEY } from "./useWorkspaces";
import { useApiClient } from "@/api";
import { renameWorkspace } from "@/features/workspaces/services/workspaces";
import type { WorkspaceFormValues } from "@/types/api/workspaces";

/** `PUT` — полная замена `name`, как и на backend. 400 по полям обрабатывает сама форма. */
export function useRenameWorkspace() {
  const api = useApiClient();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: { id: string; values: WorkspaceFormValues }) => renameWorkspace(api, input),
    meta: { silent: true },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: WORKSPACES_QUERY_KEY });
    },
  });
}
