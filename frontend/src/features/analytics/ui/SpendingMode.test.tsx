import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { EMPTY_ANALYTICS_FILTERS } from "@/lib/analytics/analyticsFilters";
import type { DailySpending } from "@/lib/analytics/dailySpending";
import { SpendingMode } from "./SpendingMode";

vi.mock("@/features/workspaces/hooks/useCurrentWorkspace", () => ({
  useCurrentWorkspace: () => ({ currency_id: "rub" }),
}));
vi.mock("@/features/currencies/hooks/useCurrencies", () => ({
  useCurrencies: () => ({ data: [{ id: "rub", code: "RUB" }] }),
}));
vi.mock("@/hooks/useToast", () => ({
  useToast: () => ({ warning: vi.fn(), error: vi.fn(), success: vi.fn(), dismiss: vi.fn() }),
}));
vi.mock("@/features/analytics/hooks/useSelectedProductLabels", () => ({
  useSelectedProductLabels: () => [],
}));
vi.mock("@/features/analytics/hooks/usePositionAnalytics", () => ({
  usePositionAnalytics: () => ({
    isSuccess: false,
    isPending: false,
    data: undefined,
  }),
}));
vi.mock("@/features/analytics/hooks/useAnalytics", () => ({
  useAnalytics: () => ({
    isSuccess: true,
    isPending: false,
    data: {
      buckets: [
        { group_key: "2026-01-01", expense: "10.00", income: "100.00" },
        { group_key: "2026-01-03", expense: "20.00", income: "200.00" },
      ],
      unconverted_currencies: [],
    },
  }),
}));
vi.mock("./SpendingChart", () => ({
  SpendingChart: ({ series, direction }: { series: DailySpending[]; direction?: string }) => (
    <div data-testid="chart" data-direction={direction}>
      {series.map((point) => `${point.day}:${point.amount}`).join(",")}
    </div>
  ),
}));

describe("SpendingMode", () => {
  it("для расходов скрывает пустые даты на графике, сохраняя их в статистике", () => {
    render(
      <SpendingMode
        direction="expense"
        range={{ dateFrom: "2026-01-01T00:00:00", dateTo: "2026-01-03T23:59:59" }}
        dateRange={null}
        filters={EMPTY_ANALYTICS_FILTERS}
        onFiltersChange={vi.fn()}
      />,
    );
    expect(screen.getByTestId("chart")).toHaveTextContent("2026-01-01:10.00,2026-01-03:20.00");
    expect(screen.getByTestId("chart")).not.toHaveTextContent("2026-01-02");
    expect(screen.getByTestId("chart")).toHaveAttribute("data-direction", "expense");
    const table = screen.getByRole("table", { name: "Статистика дневных трат" });
    expect(within(table).getByText("Сумма").closest("tr")).toHaveTextContent("30 RUB");
    expect(within(table).getByText("Минимум").closest("tr")).toHaveTextContent("0 RUB");
    expect(within(table).getByText("Средняя").closest("tr")).toHaveTextContent("10 RUB");
    expect(within(table).getByText("Медиана").closest("tr")).toHaveTextContent("10 RUB");
    expect(screen.queryByRole("radiogroup", { name: "Сумма или цена" })).not.toBeInTheDocument();
  });

  it("для пополнений читает bucket.income и показывает статистику пополнений", () => {
    render(
      <SpendingMode
        direction="income"
        range={{ dateFrom: "2026-01-01T00:00:00", dateTo: "2026-01-03T23:59:59" }}
        dateRange={null}
        filters={EMPTY_ANALYTICS_FILTERS}
        onFiltersChange={vi.fn()}
      />,
    );
    expect(screen.getByTestId("chart")).toHaveTextContent("2026-01-01:100.00,2026-01-03:200.00");
    expect(screen.getByTestId("chart")).toHaveAttribute("data-direction", "income");
    expect(screen.getByText("Всего: 300.00 RUB")).toBeInTheDocument();
    const table = screen.getByRole("table", { name: "Статистика дневных пополнений" });
    expect(within(table).getByText("Сумма").closest("tr")).toHaveTextContent("300 RUB");
    expect(within(table).getByText("Минимум").closest("tr")).toHaveTextContent("0 RUB");
    expect(within(table).getByText("Средняя").closest("tr")).toHaveTextContent("100 RUB");
    expect(within(table).getByText("Медиана").closest("tr")).toHaveTextContent("100 RUB");
  });
});
