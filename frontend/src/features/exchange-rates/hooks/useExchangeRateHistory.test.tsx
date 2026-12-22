import { QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it } from "vitest";
import { WorkspaceContext } from "@/features/workspaces/hooks/WorkspaceContext";
import { ApiClientProvider } from "@/api";
import { createQueryClient } from "@/app/createQueryClient";
import { FakeApiClient } from "@/test/FakeApiClient";
import { createToastSpy } from "@/test/toastSpy";
import { useExchangeRateHistory } from "./useExchangeRateHistory";

const WORKSPACE_ID = "ws-1";
const CURRENCY_ID = "cur-cny";

function setup() {
  const api = new FakeApiClient(() => ({
    base_currency_id: CURRENCY_ID,
    quote_currency_id: "cur-rub",
    points: [],
    wallet_points: {},
  }));
  const queryClient = createQueryClient(createToastSpy());
  function wrapper({ children }: { children: ReactNode }) {
    return (
      <ApiClientProvider client={api}>
        <QueryClientProvider client={queryClient}>
          <WorkspaceContext.Provider value={WORKSPACE_ID}>{children}</WorkspaceContext.Provider>
        </QueryClientProvider>
      </ApiClientProvider>
    );
  }
  return { api, wrapper };
}

describe("useExchangeRateHistory", () => {
  it("передаёт валюту, кошелёк и диапазон", async () => {
    const { api, wrapper } = setup();
    const { result } = renderHook(
      () =>
        useExchangeRateHistory(
          CURRENCY_ID,
          {
            includeExcluded: true,
            dateFrom: "2026-01-01T00:00:00",
            dateTo: "2026-01-31T23:59:59",
          },
          "wallet-cny",
        ),
      { wrapper },
    );

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(api.requests[0]).toMatchObject({
      path: `/api/workspaces/${WORKSPACE_ID}/analytics/rates`,
      query: {
        currency_id: CURRENCY_ID,
        wallet_id: "wallet-cny",
        include_excluded: true,
        date_from: "2026-01-01T00:00:00",
        date_to: "2026-01-31T23:59:59.999999",
      },
    });
  });

  it("не отправляет запрос без выбранной валюты", () => {
    const { api, wrapper } = setup();
    renderHook(() => useExchangeRateHistory(undefined, {}), { wrapper });
    expect(api.requests).toEqual([]);
  });

  it("передаёт tags и untagged в /analytics/rates", async () => {
    const { api, wrapper } = setup();

    const first = renderHook(
      () => useExchangeRateHistory(CURRENCY_ID, {}, undefined, { tags: ["обмен"], untagged: true }),
      { wrapper },
    );
    await waitFor(() => expect(first.result.current.isSuccess).toBe(true));
    expect(api.requests[0]?.query).toMatchObject({ tags: "обмен", untagged: true });

    const second = renderHook(
      () => useExchangeRateHistory(CURRENCY_ID, {}, undefined, { tags: [], untagged: false }),
      { wrapper },
    );
    await waitFor(() => expect(second.result.current.isSuccess).toBe(true));
    expect(api.requests[1]?.query?.tags).toBe("");
    expect(api.requests[1]?.query?.untagged).toBeUndefined();
  });
});
