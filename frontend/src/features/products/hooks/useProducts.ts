import { useInfiniteQuery, useQuery, useQueries } from "@tanstack/react-query";
import {
  forbiddenParentsKey,
  nextOffset,
  productDetailKey,
  productGroupDetailKey,
  productGroupListKey,
  productListKey,
} from "./keys";
import { useApiClient } from "@/api";
import {
  PRODUCT_PAGE_SIZE,
  getForbiddenParents,
  getProduct,
  getProductGroup,
  listProductGroups,
  listProducts,
} from "@/features/products/services/products";
import { useCurrentWorkspaceId } from "@/features/workspaces/hooks/WorkspaceContext";

export function useInfiniteProducts(
  filter: { search?: string; ungrouped?: boolean; groupId?: string },
  enabled = true,
) {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  return useInfiniteQuery({
    enabled,
    queryKey: productListKey(workspaceId, filter),
    initialPageParam: 0,
    queryFn: ({ pageParam, signal }) =>
      listProducts(
        api,
        workspaceId,
        { ...filter, limit: PRODUCT_PAGE_SIZE, offset: pageParam },
        signal,
      ),
    getNextPageParam: (_last, pages) => nextOffset(pages),
  });
}

export function useProduct(productId: string | undefined) {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  return useQuery({
    enabled: productId !== undefined,
    queryKey: productDetailKey(workspaceId, productId ?? ""),
    queryFn: ({ signal }) => getProduct(api, workspaceId, productId as string, signal),
  });
}

export function useInfiniteProductGroups(
  filter: { search?: string; root?: boolean; parentId?: string },
  enabled = true,
) {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  return useInfiniteQuery({
    enabled,
    queryKey: productGroupListKey(workspaceId, filter),
    initialPageParam: 0,
    queryFn: ({ pageParam, signal }) =>
      listProductGroups(
        api,
        workspaceId,
        { ...filter, limit: PRODUCT_PAGE_SIZE, offset: pageParam },
        signal,
      ),
    getNextPageParam: (_last, pages) => nextOffset(pages),
  });
}

export function useProductGroup(groupId: string | undefined) {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  return useQuery({
    enabled: groupId !== undefined,
    queryKey: productGroupDetailKey(workspaceId, groupId ?? ""),
    queryFn: ({ signal }) => getProductGroup(api, workspaceId, groupId as string, signal),
  });
}

export function useGroupTrail(ids: string[]) {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  return useQueries({
    queries: ids.map((id) => ({
      queryKey: productGroupDetailKey(workspaceId, id),
      queryFn: ({ signal }: { signal: AbortSignal }) =>
        getProductGroup(api, workspaceId, id, signal),
    })),
  });
}

export function useForbiddenParents(groupId: string | undefined) {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  return useQuery({
    enabled: groupId !== undefined,
    queryKey: forbiddenParentsKey(workspaceId, groupId ?? ""),
    queryFn: ({ signal }) => getForbiddenParents(api, workspaceId, groupId as string, signal),
  });
}

export function useForbiddenParentIds(groupIds: string[], enabled = true) {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  return useQueries({
    queries: groupIds.map((id) => ({
      queryKey: forbiddenParentsKey(workspaceId, id),
      enabled,
      queryFn: ({ signal }: { signal: AbortSignal }) =>
        getForbiddenParents(api, workspaceId, id, signal),
    })),
  });
}
