import { QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import { createElement, type ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { WorkspaceContext } from "@/features/workspaces/hooks/WorkspaceContext";
import { ApiError, ApiClientProvider } from "@/api";
import { createQueryClient } from "@/app/createQueryClient";
import { type FakeHandler, FakeApiClient } from "@/test/FakeApiClient";
import { createToastSpy } from "@/test/toastSpy";
import { categoriesQueryKey } from "./useCategories";
import { useCreateCategory } from "./useCreateCategory";

const TEST_WORKSPACE_ID = "workspace-1";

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
        children: createElement(WorkspaceContext.Provider, { value: TEST_WORKSPACE_ID, children }),
      }),
    );
  return { api, toast, invalidateSpy, wrapper };
}

const VALUES = { type: "income" as const, name: "Зарплата", icon: "banknote" };
const CREATED = {
  id: "1",
  ...VALUES,
  parent_id: null,
  created_at: "2026-01-01T00:00:00Z",
  updated_at: null,
};

describe("useCreateCategory", () => {
  it("успех вызывает POST и инвалидирует список категорий по префиксу", async () => {
    const { api, invalidateSpy, wrapper } = setup(() => CREATED);

    const { result } = renderHook(() => useCreateCategory(), { wrapper });
    act(() => {
      result.current.mutate(VALUES);
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(api.requests[0]).toMatchObject({
      method: "POST",
      path: `/api/workspaces/${TEST_WORKSPACE_ID}/categories`,
      body: VALUES,
    });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: categoriesQueryKey(TEST_WORKSPACE_ID) });
  });

  it("ошибка не вызывает глобальный toast сама по себе (silent)", async () => {
    const { toast, wrapper } = setup(() => {
      throw new ApiError({
        kind: "validation",
        status: 400,
        fieldErrors: { name: ["обязательно"] },
      });
    });

    const { result } = renderHook(() => useCreateCategory(), { wrapper });
    act(() => {
      result.current.mutate(VALUES);
    });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(toast.error).not.toHaveBeenCalled();
  });
});
