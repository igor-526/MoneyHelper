import { QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import { createElement, type ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { WorkspaceContext } from "@/features/workspaces/hooks/WorkspaceContext";
import { ApiError, ApiClientProvider } from "@/api";
import { createQueryClient } from "@/app/createQueryClient";
import { type FakeHandler, FakeApiClient } from "@/test/FakeApiClient";
import { expectOperationCachesInvalidated } from "@/test/operationCaches";
import { createToastSpy } from "@/test/toastSpy";
import { useDeleteTransaction } from "./useDeleteTransaction";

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

describe("useDeleteTransaction", () => {
  it("успех вызывает DELETE и инвалидирует операции, балансы, курсы и аналитику", async () => {
    const { api, invalidateSpy, wrapper } = setup(() => undefined);

    const { result } = renderHook(() => useDeleteTransaction(), { wrapper });
    act(() => {
      result.current.mutate("1");
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(api.requests[0]).toMatchObject({
      method: "DELETE",
      path: `/api/workspaces/${TEST_WORKSPACE_ID}/transactions/1`,
    });
    expectOperationCachesInvalidated(invalidateSpy, TEST_WORKSPACE_ID);
  });

  it("ошибка не обрабатывается локально — показывается общим глобальным обработчиком", async () => {
    const { toast, wrapper } = setup(() => {
      throw new ApiError({ kind: "server", status: 500 });
    });

    const { result } = renderHook(() => useDeleteTransaction(), { wrapper });
    act(() => {
      result.current.mutate("1");
    });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(toast.error).toHaveBeenCalledWith("Ошибка сервера, попробуйте позже");
  });
});
