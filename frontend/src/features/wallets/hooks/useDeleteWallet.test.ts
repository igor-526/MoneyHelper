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
import { useDeleteWallet } from "./useDeleteWallet";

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

describe("useDeleteWallet", () => {
  it("успех вызывает DELETE и инвалидирует список кошельков и общие кэши", async () => {
    const { api, invalidateSpy, wrapper } = setup(() => undefined);

    const { result } = renderHook(() => useDeleteWallet(), { wrapper });
    act(() => {
      result.current.mutate({ id: "1", confirmDelete: false });
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(api.requests[0]).toMatchObject({
      method: "DELETE",
      path: `/api/workspaces/${TEST_WORKSPACE_ID}/wallets/1`,
      query: { confirm_delete: undefined },
    });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: walletsQueryKey(TEST_WORKSPACE_ID) });
    expect(invalidateSpy).toHaveBeenCalledWith({
      queryKey: exchangeRatesQueryKey(TEST_WORKSPACE_ID),
    });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["available-wallets"] });
  });

  it("передаёт confirm_delete=true при подтверждённом последнем удалении", async () => {
    const { api, wrapper } = setup(() => undefined);

    const { result } = renderHook(() => useDeleteWallet(), { wrapper });
    act(() => {
      result.current.mutate({ id: "1", confirmDelete: true });
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(api.requests[0]).toMatchObject({
      method: "DELETE",
      path: `/api/workspaces/${TEST_WORKSPACE_ID}/wallets/1`,
      query: { confirm_delete: true },
    });
  });

  it("при 409 показывает сообщение об изменившихся подключениях и обновляет кэши", async () => {
    const { toast, invalidateSpy, wrapper } = setup(() => {
      throw new ApiError({
        kind: "conflict",
        status: 409,
        detail: "Последнее подключение: подтвердите удаление кошелька и всех его данных",
      });
    });

    const { result } = renderHook(() => useDeleteWallet(), { wrapper });
    act(() => {
      result.current.mutate({ id: "1", confirmDelete: false });
    });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(toast.error).toHaveBeenCalledWith(
      "Подключения кошелька изменились. Список обновлён. Проверьте предупреждение и повторите действие.",
    );
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["wallets"] });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["available-wallets"] });
  });

  it("прочие ошибки показываются общим глобальным обработчиком", async () => {
    const { toast, wrapper } = setup(() => {
      throw new ApiError({ kind: "validation", status: 400, detail: "Некорректный запрос" });
    });

    const { result } = renderHook(() => useDeleteWallet(), { wrapper });
    act(() => {
      result.current.mutate({ id: "1", confirmDelete: true });
    });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(toast.error).toHaveBeenCalledWith("Некорректный запрос");
  });
});
