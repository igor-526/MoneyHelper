import { useMutation } from "@tanstack/react-query";
import { useCurrentWorkspaceId } from "@/features/workspaces/WorkspaceContext";
import { useApiClient } from "@/shared/api";
import type { FileAttachment } from "./FileAttachment";

const UPLOAD_TIMEOUT_MS = 60_000;

/** Загрузка одного файла в хранилище текущего воркспейса. */
export function useUploadFile() {
  const workspaceId = useCurrentWorkspaceId();
  const api = useApiClient();
  return useMutation({
    mutationFn: (file: File) => {
      const formData = new FormData();
      formData.append("file", file);
      return api.post<FileAttachment>(`/api/workspaces/${workspaceId}/files`, formData, {
        timeoutMs: UPLOAD_TIMEOUT_MS,
      });
    },
    meta: { silent: true },
  });
}
