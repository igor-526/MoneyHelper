import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { AnalyticsFiltersPopup } from "@/features/analytics/ui/AnalyticsFiltersPopup";
import { WorkspaceContext } from "@/features/workspaces/hooks/WorkspaceContext";
import { ApiClientProvider } from "@/api";
import { createQueryClient } from "@/app/createQueryClient";
import { FakeApiClient } from "@/test/FakeApiClient";
import { createToastSpy } from "@/test/toastSpy";
import { EMPTY_OPERATION_FILTERS } from "@/lib/transactions/operationFilters";
import { OperationFiltersPopup } from "./OperationFiltersPopup";

const TEST_WORKSPACE_ID = "workspace-1";

function setup(
  tagsByType: Record<string, string[]> = { expense: ["кафе", "такси"], income: ["обмен"] },
) {
  const api = new FakeApiClient((request) => {
    if (request.path === `/api/workspaces/${TEST_WORKSPACE_ID}/wallets`) {
      return {
        items: [
          {
            id: "w1",
            name: "Наличные",
            workspace_count: 1,
            auto_topup_category_id: null,
            icon: "wallet",
            currency_id: "cur1",
            created_at: "2026-01-01T00:00:00Z",
            updated_at: null,
          },
        ],
        total: 1,
        limit: 100,
        offset: 0,
      };
    }
    if (request.path === `/api/workspaces/${TEST_WORKSPACE_ID}/categories`) {
      return {
        items: [
          {
            id: "c1",
            name: "Категория теста",
            type: request.query?.type,
            parent_id: null,
            created_at: "2026-01-01T00:00:00Z",
            updated_at: null,
            icon: "wallet",
          },
        ],
        total: 1,
        limit: 100,
        offset: 0,
      };
    }
    if (request.path === `/api/workspaces/${TEST_WORKSPACE_ID}/tags`) {
      const type = String(request.query?.type ?? "all");
      return { items: tagsByType[type] ?? [] };
    }
    return { items: [], total: 0, limit: 100, offset: 0 };
  });
  const client = createQueryClient(createToastSpy());
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>
      <ApiClientProvider client={api}>
        <WorkspaceContext.Provider value={TEST_WORKSPACE_ID}>{children}</WorkspaceContext.Provider>
      </ApiClientProvider>
    </QueryClientProvider>
  );
  return { api, wrapper };
}

async function openSelectDropdown(combobox: HTMLElement): Promise<HTMLElement> {
  await userEvent.click(combobox);
  return waitFor(() => {
    const match = [
      ...document.querySelectorAll<HTMLElement>(
        ".ant-select-dropdown:not(.ant-select-dropdown-hidden)",
      ),
    ].at(-1);
    if (!match) throw new Error("Выпадающий список не открыт");
    return match;
  });
}

describe("OperationFiltersPopup", () => {
  it("показывает мультиселект «Теги» с тегами выбранного типа, «Без тега» последним и применяет выбор", async () => {
    const { api, wrapper } = setup();
    const onApply = vi.fn();
    const onClose = vi.fn();
    render(
      <OperationFiltersPopup
        open
        onClose={onClose}
        value={EMPTY_OPERATION_FILTERS}
        categoryType="expense"
        onApply={onApply}
      />,
      { wrapper },
    );

    const dialog = await screen.findByRole("dialog");
    const tagsCombobox = within(dialog).getByRole("combobox", { name: "Теги" });
    const dropdown = await openSelectDropdown(tagsCombobox);

    await waitFor(() => expect(within(dropdown).getByText("кафе")).toBeInTheDocument());
    expect(within(dropdown).getByText("Выбрать всё")).toBeInTheDocument();
    expect(within(dropdown).getByText("Инвертировать выбор")).toBeInTheDocument();
    expect(within(dropdown).queryByText("обмен")).not.toBeInTheDocument();

    const optionLabels = [
      ...dropdown.querySelectorAll<HTMLElement>(".ant-select-item-option-content"),
    ].map((node) => node.textContent);
    expect(optionLabels).toEqual([
      "Выбрать всё",
      "Инвертировать выбор",
      "кафе",
      "такси",
      "Без тега",
    ]);

    await userEvent.click(within(dropdown).getByText("кафе"));
    await userEvent.click(within(dropdown).getByText("Без тега"));
    await userEvent.click(within(dialog).getByRole("button", { name: "Применить" }));

    expect(api.requests).toContainEqual(
      expect.objectContaining({
        path: `/api/workspaces/${TEST_WORKSPACE_ID}/tags`,
        query: { type: "expense" },
      }),
    );
    expect(onApply).toHaveBeenCalledWith(
      expect.objectContaining({ tags: ["кафе"], untagged: true }),
    );
    expect(onClose).toHaveBeenCalled();
  });

  it("поддерживает «Инвертировать выбор» и кнопку «Сбросить»", async () => {
    const { wrapper } = setup();
    const onApply = vi.fn();
    render(
      <OperationFiltersPopup
        open
        onClose={vi.fn()}
        value={{ ...EMPTY_OPERATION_FILTERS, tags: ["кафе"], untagged: false }}
        categoryType="expense"
        onApply={onApply}
      />,
      { wrapper },
    );

    const dialog = await screen.findByRole("dialog");
    const dropdown = await openSelectDropdown(
      within(dialog).getByRole("combobox", { name: "Теги" }),
    );
    await waitFor(() => expect(within(dropdown).getByText("такси")).toBeInTheDocument());
    await userEvent.click(within(dropdown).getByText("Инвертировать выбор"));
    await userEvent.click(within(dialog).getByRole("button", { name: "Применить" }));

    expect(onApply).toHaveBeenCalledWith(
      expect.objectContaining({ tags: ["такси"], untagged: true }),
    );
  });

  it("не показывает фильтр «Теги» и не запрашивает /tags на вкладке без categoryType", async () => {
    const { api, wrapper } = setup();
    render(
      <OperationFiltersPopup
        open
        onClose={vi.fn()}
        value={EMPTY_OPERATION_FILTERS}
        categoryType={undefined}
        onApply={vi.fn()}
      />,
      { wrapper },
    );

    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).queryByRole("combobox", { name: "Теги" })).not.toBeInTheDocument();
    expect(api.requests.some((r) => r.path === `/api/workspaces/${TEST_WORKSPACE_ID}/tags`)).toBe(
      false,
    );
  });
});

describe.each([
  { name: "Операции", Component: OperationFiltersPopup },
  { name: "Аналитика", Component: AnalyticsFiltersPopup },
])("$name: нормализация только изменённых полей", ({ Component }) => {
  it("внешние кнопки очищают только своё поле в черновике до применения", async () => {
    const { wrapper } = setup();
    const onApply = vi.fn();
    const value = {
      ...EMPTY_OPERATION_FILTERS,
      walletIds: ["w1"],
      categoryIds: ["c1"],
      tags: ["кафе"],
      untagged: true,
    };
    render(
      <Component open onClose={vi.fn()} value={value} categoryType="expense" onApply={onApply} />,
      { wrapper },
    );
    const dialog = await screen.findByRole("dialog");
    const walletClear = within(dialog).getByRole("button", { name: "Очистить фильтр: Кошелёк" });
    const categoryClear = within(dialog).getByRole("button", {
      name: "Очистить фильтр: Категория",
    });
    const tagsClear = within(dialog).getByRole("button", { name: "Очистить фильтр: Теги" });
    await userEvent.click(tagsClear);
    expect(tagsClear).toBeDisabled();
    expect(walletClear).toBeEnabled();
    expect(categoryClear).toBeEnabled();
    expect(onApply).not.toHaveBeenCalled();
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("button", { name: "Применить" }));
    expect(onApply).toHaveBeenLastCalledWith({ ...value, tags: undefined, untagged: undefined });
    await userEvent.click(walletClear);
    expect(categoryClear).toBeEnabled();
    await userEvent.click(categoryClear);
    expect(onApply).toHaveBeenCalledTimes(1);
    await userEvent.click(within(dialog).getByRole("button", { name: "Применить" }));
    expect(onApply).toHaveBeenLastCalledWith({
      dateRange: null,
      walletIds: undefined,
      categoryIds: undefined,
      tags: undefined,
      untagged: undefined,
    });
  });

  it.each(["expense", "income"] as const)(
    "снимает последний кошелёк, категорию и «Без тега» в направлении %s только после применения",
    async (categoryType) => {
      const { wrapper } = setup();
      const onApply = vi.fn();
      const value = {
        ...EMPTY_OPERATION_FILTERS,
        walletIds: ["w1"],
        categoryIds: ["c1"],
        tags: [],
        untagged: true,
      };
      render(
        <Component
          open
          onClose={vi.fn()}
          value={value}
          categoryType={categoryType}
          onApply={onApply}
        />,
        { wrapper },
      );
      const dialog = await screen.findByRole("dialog");
      for (const [label, option] of [
        ["Кошелёк", "Наличные"],
        ["Категория", "Категория теста"],
        ["Теги", "Без тега"],
      ] as const) {
        const dropdown = await openSelectDropdown(
          within(dialog).getByRole("combobox", { name: label }),
        );
        await userEvent.click(await within(dropdown).findByText(option));
      }
      expect(onApply).not.toHaveBeenCalled();
      await userEvent.click(within(dialog).getByRole("button", { name: "Применить" }));
      expect(onApply).toHaveBeenCalledExactlyOnceWith({
        dateRange: null,
        walletIds: undefined,
        categoryIds: undefined,
        tags: undefined,
        untagged: undefined,
      });
    },
  );

  it.each(["Выбрать всё", "Инвертировать выбор"])(
    "команда «%s» выбирает все пункты и повторно снимает ограничение",
    async (command) => {
      const { wrapper } = setup();
      const onApply = vi.fn();
      render(
        <Component
          open
          onClose={vi.fn()}
          value={EMPTY_OPERATION_FILTERS}
          categoryType="expense"
          onApply={onApply}
        />,
        { wrapper },
      );
      const dialog = await screen.findByRole("dialog");
      for (const label of ["Кошелёк", "Категория", "Теги"]) {
        const dropdown = await openSelectDropdown(
          within(dialog).getByRole("combobox", { name: label }),
        );
        await waitFor(() =>
          expect(dropdown.querySelectorAll(".ant-select-item-option").length).toBeGreaterThan(2),
        );
        await userEvent.click(within(dropdown).getByText(command));
        await userEvent.click(within(dropdown).getByText(command));
        expect(dropdown.querySelectorAll(".ant-select-item-option-selected")).toHaveLength(0);
      }
      await userEvent.click(within(dialog).getByRole("button", { name: "Применить" }));
      expect(onApply).toHaveBeenCalledWith({
        dateRange: null,
        walletIds: undefined,
        categoryIds: undefined,
        tags: undefined,
        untagged: undefined,
      });
    },
  );

  it("не переписывает старые явные пустые массивы при открытии и изменении соседнего поля", async () => {
    const { wrapper } = setup();
    const onApply = vi.fn();
    const onClose = vi.fn();
    const value = { ...EMPTY_OPERATION_FILTERS, walletIds: [], categoryIds: [], tags: [] };
    const { rerender } = render(
      <Component open onClose={onClose} value={value} categoryType="expense" onApply={onApply} />,
      { wrapper },
    );
    let dialog = await screen.findByRole("dialog");
    await userEvent.click(within(dialog).getByRole("button", { name: /Close|Закрыть/ }));
    expect(onClose).toHaveBeenCalled();
    expect(onApply).not.toHaveBeenCalled();
    rerender(
      <Component
        open={false}
        onClose={onClose}
        value={value}
        categoryType="expense"
        onApply={onApply}
      />,
    );
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    rerender(
      <Component open onClose={onClose} value={value} categoryType="expense" onApply={onApply} />,
    );
    dialog = await screen.findByRole("dialog");
    await userEvent.click(within(dialog).getByRole("button", { name: "Применить" }));
    expect(onApply).toHaveBeenLastCalledWith(value);
    const dropdown = await openSelectDropdown(
      within(dialog).getByRole("combobox", { name: "Кошелёк" }),
    );
    await userEvent.click(await within(dropdown).findByText("Наличные"));
    await userEvent.click(within(dialog).getByRole("button", { name: "Применить" }));
    expect(onApply).toHaveBeenLastCalledWith({ ...value, walletIds: ["w1"] });
  });
});
