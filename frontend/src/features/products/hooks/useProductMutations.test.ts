import { QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, screen, waitFor } from "@testing-library/react";
import { createElement, type ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { productGroupsQueryKey, productsQueryKey } from "./keys";
import { useAddProductGroupLinks, useCreateProductGroup } from "./useProductMutations";
import { WorkspaceContext } from "@/features/workspaces/hooks/WorkspaceContext";
import { ApiError, ApiClientProvider } from "@/api";
import { createQueryClient } from "@/app/createQueryClient";
import { ToastProvider } from "@/app/ToastProvider";
import { type FakeHandler, FakeApiClient } from "@/test/FakeApiClient";
import { createToastSpy } from "@/test/toastSpy";

const WORKSPACE_ID = "workspace-1";
const GROUP = {
  id: "g1",
  name: "Молоко",
  product_count: 0,
  group_count: 0,
  parent_count: 0,
};

function setup(handler: FakeHandler) {
  const api = new FakeApiClient(handler);
  const toast = createToastSpy();
  const client = createQueryClient(toast);
  const invalidateSpy = vi.spyOn(client, "invalidateQueries");
  const wrapper = ({ children }: { children: ReactNode }) =>
    createElement(
      QueryClientProvider,
      { client },
      createElement(ApiClientProvider, {
        client: api,
        children: createElement(WorkspaceContext.Provider, {
          value: WORKSPACE_ID,
          children: createElement(ToastProvider, { children }),
        }),
      }),
    );
  return { api, toast, invalidateSpy, wrapper };
}

describe("мутации товаров", () => {
  it("создание группы инвалидирует списки товаров и групп", async () => {
    const { api, invalidateSpy, wrapper } = setup(() => GROUP);
    const { result } = renderHook(() => useCreateProductGroup(), { wrapper });
    act(() => {
      result.current.mutate({ name: "Молоко", parent_ids: ["g-parent"] });
    });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(api.requests[0]).toMatchObject({
      method: "POST",
      path: `/api/workspaces/${WORKSPACE_ID}/product-groups`,
      body: { name: "Молоко", parent_ids: ["g-parent"] },
    });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: productsQueryKey(WORKSPACE_ID) });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: productGroupsQueryKey(WORKSPACE_ID) });
  });

  it("ошибка цикла не обновляет кэш и не дублирует глобальный toast", async () => {
    const detail = "Нельзя добавить группу «Молоко» саму в себя";
    const { toast, invalidateSpy, wrapper } = setup(() => {
      throw new ApiError({ kind: "conflict", status: 409, detail });
    });
    const { result } = renderHook(() => useAddProductGroupLinks(), { wrapper });
    act(() => {
      result.current.mutate({ parent_ids: ["g1"], product_ids: [], group_ids: ["g1"] });
    });
    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(toast.error).not.toHaveBeenCalled();
    expect(invalidateSpy).not.toHaveBeenCalled();
    expect(await screen.findByRole("alert")).toHaveTextContent(detail);
  });
});
