import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { expect, it } from "vitest";
import { WorkspaceContext } from "@/features/workspaces/hooks/WorkspaceContext";
import { ApiClientProvider } from "@/api";
import { createQueryClient } from "@/app/createQueryClient";
import { FakeApiClient } from "@/test/FakeApiClient";
import { createToastSpy } from "@/test/toastSpy";
import { RateHistoryTab } from "./RateHistoryTab";

it("немедленно применяет и очищает теги в запросах истории курса, сохраняя прочие ограничения", async () => {
  let workspaceId = "workspace-1";
  const api = new FakeApiClient((request) => {
    if (request.path === "/api/currencies") {
      return {
        items: [
          { id: "rub", code: "RUB", name: "Рубль", decimal_places: 2 },
          { id: "cny", code: "CNY", name: "Юань", decimal_places: 2 },
        ],
        total: 2,
        limit: 100,
        offset: 0,
      };
    }
    if (request.path.endsWith("/exchange-rates")) {
      return {
        workspace_currency: { id: "rub", code: "RUB" },
        currencies: [
          {
            currency: { id: "cny", code: "CNY" },
            wallets: [{ id: "wallet-cny", name: "Кошелёк CNY", rate: null, fixed_rates: [] }],
          },
        ],
      };
    }
    if (request.path.endsWith("/tags")) return { items: ["обмен", "бонус"] };
    if (request.path.endsWith("/analytics/rates")) {
      return {
        base_currency_id: "cny",
        quote_currency_id: "rub",
        points: [{ date: "2026-01-01", rate: "10" }],
        wallet_points: { "wallet-cny": [{ date: "2026-01-01", rate: "10" }] },
      };
    }
    throw new Error(`Неожиданный запрос: ${request.path}`);
  });
  const client = createQueryClient(createToastSpy());
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>
      <ApiClientProvider client={api}>
        <WorkspaceContext.Provider value={workspaceId}>{children}</WorkspaceContext.Provider>
      </ApiClientProvider>
    </QueryClientProvider>
  );
  const historyRequests = () =>
    api.requests.filter((request) => request.path.endsWith("/analytics/rates"));
  const { rerender } = render(<RateHistoryTab />, { wrapper });
  await screen.findByRole("img", { name: "График курса CNY к RUB" });
  expect(historyRequests().at(-1)?.query).toEqual({ currency_id: "cny" });
  const tagsInput = screen.getByRole("combobox", { name: "Теги" });
  expect(
    tagsInput.closest(".ant-select")?.querySelectorAll(".ant-select-selection-item"),
  ).toHaveLength(0);
  expect(api.requests.filter((request) => request.path.endsWith("/tags"))).toEqual([
    expect.objectContaining({ query: { type: "income" } }),
  ]);
  await userEvent.click(screen.getByRole("checkbox", { name: /Включать операции/ }));
  await userEvent.click(screen.getByRole("button", { name: "Месяц" }));
  await userEvent.click(screen.getByRole("combobox", { name: "Кошелёк" }));
  await userEvent.click(
    await screen.findByText("Кошелёк CNY", { selector: ".ant-select-item-option-content" }),
  );
  await waitFor(() =>
    expect(historyRequests().at(-1)?.query).toMatchObject({
      currency_id: "cny",
      wallet_id: "wallet-cny",
      include_excluded: true,
      date_from: expect.any(String),
      date_to: expect.any(String),
    }),
  );
  const retainedQuery = historyRequests().at(-1)?.query;
  await userEvent.click(tagsInput);
  const dropdown = await waitFor(() => {
    const visible = [
      ...document.querySelectorAll<HTMLElement>(
        ".ant-select-dropdown:not(.ant-select-dropdown-hidden)",
      ),
    ].at(-1);
    if (!visible) throw new Error("Выпадающий список тегов не открыт");
    return visible;
  });
  for (const { label, expected } of [
    { label: "обмен", expected: { tags: "обмен" } },
    { label: "Без тега", expected: { tags: "обмен", untagged: true } },
    { label: "обмен", expected: { untagged: true } },
    { label: "Без тега", expected: {} },
  ]) {
    await userEvent.click(within(dropdown).getByText(label));
    await waitFor(() =>
      expect(historyRequests().at(-1)?.query).toEqual({ ...retainedQuery, ...expected }),
    );
  }
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(screen.getByRole("img", { name: "График курса CNY к RUB" })).toBeInTheDocument();
  expect(screen.getByRole("table", { name: "Статистика курса" })).toBeInTheDocument();
  await userEvent.click(within(dropdown).getByText("обмен"));
  await waitFor(() => expect(historyRequests().at(-1)?.query?.tags).toBe("обмен"));
  await userEvent.click(within(dropdown).getByText("Без тега"));
  await waitFor(() =>
    expect(historyRequests().at(-1)?.query).toEqual({
      ...retainedQuery,
      tags: "обмен",
      untagged: true,
    }),
  );
  await userEvent.keyboard("{Escape}");
  const clearTags = screen.getByRole("button", { name: "Очистить фильтр: Теги" });
  await userEvent.click(clearTags);
  await waitFor(() => expect(historyRequests().at(-1)?.query).toEqual(retainedQuery));
  expect(clearTags).toBeDisabled();
  await waitFor(() => expect(tagsInput).toHaveAttribute("aria-expanded", "false"));
  await userEvent.click(tagsInput);
  await userEvent.click(within(dropdown).getByText("обмен"));
  await waitFor(() => expect(historyRequests().at(-1)?.query?.tags).toBe("обмен"));
  workspaceId = "workspace-2";
  rerender(<RateHistoryTab />);
  await waitFor(() => {
    expect(historyRequests().at(-1)?.path).toBe("/api/workspaces/workspace-2/analytics/rates");
    expect(historyRequests().at(-1)?.query).toEqual({ currency_id: "cny" });
  });
});
