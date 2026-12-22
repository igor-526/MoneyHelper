import { QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import { createElement, type ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { exchangeRatesQueryKey } from "@/features/exchange-rates/hooks/useExchangeRates";
import { WorkspaceContext } from "@/features/workspaces/hooks/WorkspaceContext";
import { ApiError, ApiClientProvider } from "@/api";
import { createQueryClient } from "@/app/createQueryClient";
import { type FakeHandler, FakeApiClient } from "@/test/FakeApiClient";
import { createToastSpy } from "@/test/toastSpy";
import { walletsQueryKey } from "./useWallets";
import { useUpdateWallet } from "./useUpdateWallet";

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

const VALUES = { name: "Наличные", icon: "wallet", currency_id: "10" };
const UPDATED = {
  id: "1",
  ...VALUES,
  workspace_count: 1,
  auto_topup_category_id: null,
  created_at: "2026-01-01T00:00:00Z",
  updated_at: null,
};

describe("useUpdateWallet", () => {
  it("успех вызывает PUT и инвалидирует список кошельков", async () => {
    const { api, invalidateSpy, wrapper } = setup(() => UPDATED);

    const { result } = renderHook(() => useUpdateWallet(), { wrapper });
    act(() => {
      result.current.mutate({ id: "1", values: VALUES });
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(api.requests[0]).toMatchObject({
      method: "PUT",
      path: `/api/workspaces/${TEST_WORKSPACE_ID}/wallets/1`,
      body: VALUES,
    });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: walletsQueryKey(TEST_WORKSPACE_ID) });
    expect(invalidateSpy).toHaveBeenCalledWith({
      queryKey: exchangeRatesQueryKey(TEST_WORKSPACE_ID),
    });
  });

  it("ошибка не вызывает глобальный toast сама по себе (silent)", async () => {
    const { toast, wrapper } = setup(() => {
      throw new ApiError({
        kind: "validation",
        status: 400,
        fieldErrors: { name: ["обязательно"] },
      });
    });

    const { result } = renderHook(() => useUpdateWallet(), { wrapper });
    act(() => {
      result.current.mutate({ id: "1", values: VALUES });
    });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(toast.error).not.toHaveBeenCalled();
  });
});
