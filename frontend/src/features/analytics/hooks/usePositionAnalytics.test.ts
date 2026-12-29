import { QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import { createElement, type ReactNode } from "react";
import { describe, expect, it } from "vitest";
import { WorkspaceContext } from "@/features/workspaces/hooks/WorkspaceContext";
import { ApiClientProvider } from "@/api";
import { createQueryClient } from "@/app/createQueryClient";
import { type FakeHandler, FakeApiClient } from "@/test/FakeApiClient";
import { createToastSpy } from "@/test/toastSpy";
import { usePositionAnalytics } from "./usePositionAnalytics";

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
  return { api, wrapper };
}

const RESULT = {
  display_currency_id: "cur1",
  unconverted_currencies: [],
  missing_ids: [],
  mode: "sum" as const,
  buckets: [{ group_key: "2026-01-01", income: "0", expense: "80.00" }],
};

describe("usePositionAnalytics", () => {
  it("передаёт товары, группы и режим в /analytics/positions", async () => {
    const { api, wrapper } = setup(() => RESULT);
    const { result } = renderHook(
      () =>
        usePositionAnalytics(
          {
            mode: "sum",
            productIds: ["p1", "p2"],
            productGroupIds: ["g1"],
            walletIds: ["w1"],
            categoryIds: ["c1"],
            tags: ["обед"],
            untagged: true,
          },
          true,
        ),
      { wrapper },
    );

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(api.requests[0]).toMatchObject({
      method: "GET",
      path: `/api/workspaces/${TEST_WORKSPACE_ID}/analytics/positions`,
      query: {
        mode: "sum",
        product_ids: "p1,p2",
        group_ids: "g1",
        wallet_ids: "w1",
        category_ids: "c1",
        tags: "обед",
        untagged: true,
      },
    });
  });

  it("не запрашивает позиции, пока хук выключен", async () => {
    const { api, wrapper } = setup(() => RESULT);
    renderHook(() => usePositionAnalytics({ mode: "price", productIds: ["p1"] }, false), {
      wrapper,
    });
    expect(api.requests).toHaveLength(0);
  });
});
