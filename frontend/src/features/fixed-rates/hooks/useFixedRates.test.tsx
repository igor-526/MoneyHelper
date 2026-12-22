import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it } from "vitest";
import { exchangeRateHistoryQueryKey } from "@/features/exchange-rates/hooks/useExchangeRateHistory";
import { exchangeRatesQueryKey } from "@/features/exchange-rates/hooks/useExchangeRates";
import { WorkspaceContext } from "@/features/workspaces/hooks/WorkspaceContext";
import { ApiClientProvider } from "@/api";
import { FakeApiClient } from "@/test/FakeApiClient";
import { useDeleteFixedRate, useSaveFixedRate } from "./useFixedRates";

const WORKSPACE = "workspace";
const VALUES = {
  wallet_id: "upay",
  target_currency_id: "cny",
  rate: "7.25",
  occurred_at: "2026-11-30T10:00:00",
};

describe("кеш аналитики ручных курсов", () => {
  it("сбрасывает варианты пар и графики во всех воркспейсах после каждого изменения", async () => {
    const api = new FakeApiClient(({ method }) =>
      method === "DELETE" ? undefined : { ...VALUES, id: "fixed-rate" },
    );
    const client = new QueryClient();
    const wrapper = ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={client}>
        <ApiClientProvider client={api}>
          <WorkspaceContext.Provider value={WORKSPACE}>{children}</WorkspaceContext.Provider>
        </ApiClientProvider>
      </QueryClientProvider>
    );
    const { result } = renderHook(
      () => ({
        add: useSaveFixedRate(),
        edit: useSaveFixedRate("fixed-rate"),
        remove: useDeleteFixedRate(),
      }),
      { wrapper },
    );

    const pairsKey = exchangeRatesQueryKey(WORKSPACE);
    const chartKey = [...exchangeRateHistoryQueryKey(WORKSPACE), "cny", "upay", {}];
    const anotherChartKey = [...exchangeRateHistoryQueryKey("another"), "cny", "upay", {}];

    for (const change of [
      () => result.current.add.mutateAsync(VALUES),
      () => result.current.edit.mutateAsync(VALUES),
      () => result.current.remove.mutateAsync("fixed-rate"),
    ]) {
      client.setQueryData(pairsKey, []);
      client.setQueryData(chartKey, []);
      client.setQueryData(anotherChartKey, []);

      await act(async () => {
        await change();
      });

      expect(client.getQueryState(pairsKey)?.isInvalidated).toBe(true);
      expect(client.getQueryState(chartKey)?.isInvalidated).toBe(true);
      expect(client.getQueryState(anotherChartKey)?.isInvalidated).toBe(true);
    }
  });
});
