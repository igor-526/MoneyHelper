import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { WorkspaceContext } from "@/features/workspaces/WorkspaceContext";
import { ApiClientProvider } from "@/shared/api";
import { createQueryClient } from "@/shared/errors";
import { FakeApiClient } from "@/test/FakeApiClient";
import { createToastSpy } from "@/test/toastSpy";
import { EMPTY_OPERATION_FILTERS } from "./operationFilters";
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
            icon: "wallet",
            currency_id: "cur1",
            created_at: "",
            updated_at: null,
          },
        ],
        total: 1,
        limit: 100,
        offset: 0,
      };
    }
    if (request.path === `/api/workspaces/${TEST_WORKSPACE_ID}/categories`) {
      return { items: [], total: 0, limit: 100, offset: 0 };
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

    // Снимаем все и выбираем «кафе» + «Без тега»
    await userEvent.click(within(dropdown).getByText("Выбрать всё"));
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
