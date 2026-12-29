import { useQueries } from "@tanstack/react-query";
import { ApiError, useApiClient } from "@/api";
import { productDetailKey, productGroupDetailKey } from "@/features/products/hooks/keys";
import { getProduct, getProductGroup } from "@/features/products/services/products";
import { useCurrentWorkspaceId } from "@/features/workspaces/hooks/WorkspaceContext";

export interface SelectedProductLabel {
  id: string;
  name: string;
  kind: "product" | "group";
}

async function loadLabel<T>(load: () => Promise<T>): Promise<T | null> {
  try {
    return await load();
  } catch (error) {
    if (error instanceof ApiError && error.kind === "not_found") return null;
    throw error;
  }
}

function labelName(item: { name: string } | null | undefined, fallback: string): string {
  if (item === undefined) return "…";
  return item?.name ?? fallback;
}

export function useSelectedProductLabels(productIds: string[], groupIds: string[]) {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  const products = useQueries({
    queries: productIds.map((id) => ({
      queryKey: [...productDetailKey(workspaceId, id), "label"],
      queryFn: ({ signal }: { signal: AbortSignal }) =>
        loadLabel(() => getProduct(api, workspaceId, id, signal)),
    })),
  });
  const groups = useQueries({
    queries: groupIds.map((id) => ({
      queryKey: [...productGroupDetailKey(workspaceId, id), "label"],
      queryFn: ({ signal }: { signal: AbortSignal }) =>
        loadLabel(() => getProductGroup(api, workspaceId, id, signal)),
    })),
  });
  const labels: SelectedProductLabel[] = [
    ...productIds.map((id, index) => ({
      id,
      name: labelName(products[index]?.data, "Товар"),
      kind: "product" as const,
    })),
    ...groupIds.map((id, index) => ({
      id,
      name: labelName(groups[index]?.data, "Группа"),
      kind: "group" as const,
    })),
  ];
  return labels;
}
