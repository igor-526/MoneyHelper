import { useMutation } from "@tanstack/react-query";
import { useApiClient } from "@/api";
import { uploadFile } from "@/features/files/services/files";
import { useCurrentWorkspaceId } from "@/features/workspaces/hooks/WorkspaceContext";

/** Загрузка одного файла в хранилище текущего воркспейса. */
export function useUploadFile() {
  const workspaceId = useCurrentWorkspaceId();
  const api = useApiClient();
  return useMutation({
    mutationFn: (file: File) => uploadFile(api, workspaceId, file),
    meta: { silent: true },
  });
}
