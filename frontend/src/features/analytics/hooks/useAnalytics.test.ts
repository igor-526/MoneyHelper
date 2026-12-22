import { QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import { createElement, type ReactNode } from "react";
import { describe, expect, it } from "vitest";
import { WorkspaceContext } from "@/features/workspaces/hooks/WorkspaceContext";
import { ApiError, ApiClientProvider } from "@/api";
import { createQueryClient } from "@/app/createQueryClient";
import { type FakeHandler, FakeApiClient } from "@/test/FakeApiClient";
import { createToastSpy } from "@/test/toastSpy";
import { useAnalytics } from "./useAnalytics";

const TEST_WORKSPACE_ID = "workspace-1";

function setup(handler: FakeHandler) {
  const api = new FakeApiClient(handler);
  const toast = createToastSpy();
  const client = createQueryClient(toast);
  const wrapper = ({ children }: { children: ReactNode }) =>
    createElement(
      QueryClientProvider,
      { client },
      createElement(ApiClientProvider, {
        client: api,
        children: createElement(WorkspaceContext.Provider, { value: TEST_WORKSPACE_ID, children }),
      }),
    );
  return { api, toast, wrapper };
}

const RESULT = {
  display_currency_id: "cur1",
  buckets: [{ group_key: "c1", income: "0", expense: "100.00" }],
  unconverted_currencies: [],
};

describe("useAnalytics", () => {
  it("без диапазона запрос идёт без date_from/date_to, wallet_ids/category_ids и display_currency", async () => {
    const { api, wrapper } = setup(() => RESULT);

    const { result } = renderHook(() => useAnalytics({ groupBy: "category", type: "expense" }), {
      wrapper,
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data).toEqual(RESULT);
    expect(api.requests[0]).toMatchObject({
      method: "GET",
      path: `/api/workspaces/${TEST_WORKSPACE_ID}/analytics`,
      query: { group_by: "category", type: "expense" },
    });
    expect(api.requests[0]?.query?.display_currency).toBeUndefined();
    expect(api.requests[0]?.query?.wallet_ids).toBeUndefined();
    expect(api.requests[0]?.query?.category_ids).toBeUndefined();
  });

  it("диапазон передаётся как date_from/date_to", async () => {
    const { api, wrapper } = setup(() => RESULT);

    const { result } = renderHook(
      () =>
        useAnalytics({
          groupBy: "category",
          type: "expense",
          dateFrom: "2026-01-01T00:00:00.000Z",
          dateTo: "2026-01-31T23:59:59.999Z",
        }),
      { wrapper },
    );

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(api.requests[0]?.query).toMatchObject({
      date_from: "2026-01-01T00:00:00.000Z",
      date_to: "2026-01-31T23:59:59.999Z",
    });
  });

  it("сериализует walletIds и categoryIds через запятую, а пустые массивы как пустую строку", async () => {
    const { api, wrapper } = setup(() => RESULT);

    const first = renderHook(
      () =>
        useAnalytics({
          groupBy: "day",
          type: "income",
          walletIds: ["w1", "w2"],
          categoryIds: ["c1", "c2"],
        }),
      { wrapper },
    );
    await waitFor(() => expect(first.result.current.isSuccess).toBe(true));
    expect(api.requests[0]?.query).toMatchObject({
      group_by: "day",
      type: "income",
      wallet_ids: "w1,w2",
      category_ids: "c1,c2",
    });

    const second = renderHook(
      () =>
        useAnalytics({
          groupBy: "category",
          type: "expense",
          walletIds: [],
          categoryIds: [],
        }),
      { wrapper },
    );
    await waitFor(() => expect(second.result.current.isSuccess).toBe(true));
    expect(api.requests[1]?.query).toMatchObject({
      wallet_ids: "",
      category_ids: "",
    });
  });

  it("передаёт tags и untagged в query /analytics", async () => {
    const { api, wrapper } = setup(() => RESULT);

    const first = renderHook(
      () =>
        useAnalytics({
          groupBy: "category",
          type: "expense",
          tags: ["кафе", "такси"],
          untagged: true,
        }),
      { wrapper },
    );
    await waitFor(() => expect(first.result.current.isSuccess).toBe(true));
    expect(api.requests[0]?.query).toMatchObject({ tags: "кафе,такси", untagged: true });

    const second = renderHook(
      () =>
        useAnalytics({
          groupBy: "day",
          type: "income",
          tags: [],
          untagged: false,
        }),
      { wrapper },
    );
    await waitFor(() => expect(second.result.current.isSuccess).toBe(true));
    expect(api.requests[1]?.query?.tags).toBe("");
    expect(api.requests[1]?.query?.untagged).toBeUndefined();
  });

  it("ошибка показывается toast общим обработчиком", async () => {
    const { toast, wrapper } = setup(() => {
      throw new ApiError({ kind: "not_found", status: 404, detail: "Не найдено" });
    });

    renderHook(() => useAnalytics({ groupBy: "category", type: "expense" }), { wrapper });

    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Не найдено"));
  });
});
