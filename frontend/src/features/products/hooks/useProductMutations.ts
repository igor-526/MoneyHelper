import { useMutation, useQueryClient } from "@tanstack/react-query";
import { productGroupsQueryKey, productsQueryKey } from "./keys";
import { useApiClient } from "@/api";
import {
  addProductGroupLinks,
  createProductGroup,
  deleteProductGroup,
  deleteProductGroupLinks,
  renameProductGroup,
} from "@/features/products/services/products";
import { useCurrentWorkspaceId } from "@/features/workspaces/hooks/WorkspaceContext";
import { useToast } from "@/hooks/useToast";
import { resolveErrorMessage, toApiError } from "@/lib/errors";
import type {
  ProductGroupCreate,
  ProductGroupLinksAdd,
  ProductGroupLinksDelete,
  ProductGroupRename,
} from "@/types/api/products";

function useInvalidateProducts() {
  const queryClient = useQueryClient();
  const workspaceId = useCurrentWorkspaceId();
  return () => {
    void queryClient.invalidateQueries({ queryKey: productsQueryKey(workspaceId) });
    void queryClient.invalidateQueries({ queryKey: productGroupsQueryKey(workspaceId) });
  };
}

/** 400 по полям и 409 на дубль названия показывает форма, поэтому глобальный toast отключён. */
export function useCreateProductGroup() {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  const invalidate = useInvalidateProducts();
  return useMutation({
    mutationFn: (values: ProductGroupCreate) => createProductGroup(api, workspaceId, values),
    meta: { silent: true },
    onSuccess: invalidate,
  });
}

/** Переименование: дубль названия обрабатывает форма. */
export function useRenameProductGroup() {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  const invalidate = useInvalidateProducts();
  return useMutation({
    mutationFn: (input: { id: string; values: ProductGroupRename }) =>
      renameProductGroup(api, workspaceId, input.id, input.values),
    meta: { silent: true },
    onSuccess: invalidate,
  });
}

export function useDeleteProductGroup() {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  const invalidate = useInvalidateProducts();
  return useMutation({
    mutationFn: (id: string) => deleteProductGroup(api, workspaceId, id),
    onSuccess: invalidate,
  });
}

/**
 * Пакетное добавление связей. Глобальный toast отключён: цикл (409) и 404 показывает само действие
 * текстом сервера, списки при ошибке не инвалидируются.
 */
export function useAddProductGroupLinks() {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  const invalidate = useInvalidateProducts();
  const toast = useToast();
  return useMutation({
    mutationFn: (values: ProductGroupLinksAdd) => addProductGroupLinks(api, workspaceId, values),
    meta: { silent: true },
    onSuccess: invalidate,
    onError: (error) => toast.error(resolveErrorMessage(toApiError(error))),
  });
}

/** Пакетное удаление связей одной группы. Ошибку показывает само действие. */
export function useDeleteProductGroupLinks() {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  const invalidate = useInvalidateProducts();
  const toast = useToast();
  return useMutation({
    mutationFn: (values: ProductGroupLinksDelete) =>
      deleteProductGroupLinks(api, workspaceId, values),
    meta: { silent: true },
    onSuccess: invalidate,
    onError: (error) => toast.error(resolveErrorMessage(toApiError(error))),
  });
}
