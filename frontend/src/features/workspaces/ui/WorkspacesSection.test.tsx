import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { ApiClientProvider } from "@/api";
import { createQueryClient } from "@/app/createQueryClient";
import { ToastProvider } from "@/app/ToastProvider";
import { type FakeHandler, FakeApiClient } from "@/test/FakeApiClient";
import { createToastSpy } from "@/test/toastSpy";
import { WorkspaceActionsContext } from "@/features/workspaces/hooks/WorkspaceActionsContext";
import { WorkspaceContext } from "@/features/workspaces/hooks/WorkspaceContext";
import { WorkspacesSection } from "./WorkspacesSection";

const WORKSPACES_PAGE = {
  items: [
    {
      id: "1",
      name: "Личное",
      currency_id: "c1",
      created_at: "2026-01-01T00:00:00Z",
      updated_at: null,
    },
    {
      id: "2",
      name: "Поездка в Китай",
      currency_id: "c2",
      created_at: "2026-01-02T00:00:00Z",
      updated_at: null,
    },
  ],
  total: 2,
  limit: 100,
  offset: 0,
};

const CURRENCIES_PAGE = {
  items: [
    { id: "c1", code: "RUB", name: "Российский рубль", decimal_places: 2 },
    { id: "c2", code: "CNY", name: "Юань", decimal_places: 2 },
  ],
  total: 2,
  limit: 100,
  offset: 0,
};

const handle =
  (workspaces: unknown): FakeHandler =>
  (request) =>
    request.path === "/api/currencies" ? CURRENCIES_PAGE : workspaces;

function setup(handler: FakeHandler, switchWorkspace: (id: string) => void = vi.fn()) {
  const api = new FakeApiClient(handler);
  const client = createQueryClient(createToastSpy());
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>
      <ApiClientProvider client={api}>
        <WorkspaceContext.Provider value="1">
          <WorkspaceActionsContext.Provider value={{ switchWorkspace }}>
            <ToastProvider>{children}</ToastProvider>
          </WorkspaceActionsContext.Provider>
        </WorkspaceContext.Provider>
      </ApiClientProvider>
    </QueryClientProvider>
  );
  return { api, wrapper };
}

describe("WorkspacesSection", () => {
  it("текущий воркспейс выделен рамкой и без кнопки переключения", async () => {
    const { wrapper } = setup(handle(WORKSPACES_PAGE));
    render(<WorkspacesSection />, { wrapper });

    const currentRow = await screen.findByRole("group", { name: "Личное" });
    expect(currentRow).toHaveAttribute("aria-current", "true");
    expect(currentRow.style.borderColor).toBeTruthy();
    expect(within(currentRow).queryByRole("button", { name: /Личное/ })).not.toBeInTheDocument();
  });

  it("у каждого воркспейса показан код его валюты", async () => {
    const { wrapper } = setup(handle(WORKSPACES_PAGE));
    render(<WorkspacesSection />, { wrapper });

    const first = await screen.findByRole("group", { name: "Личное" });
    const second = screen.getByRole("group", { name: "Поездка в Китай" });
    expect(await within(first).findByText("RUB")).toBeInTheDocument();
    expect(await within(second).findByText("CNY")).toBeInTheDocument();
  });

  it("нажатие на неактивный воркспейс вызывает switchWorkspace", async () => {
    const switchWorkspace = vi.fn();
    const { wrapper } = setup(handle(WORKSPACES_PAGE), switchWorkspace);
    render(<WorkspacesSection />, { wrapper });

    const row = await screen.findByRole("group", { name: "Поездка в Китай" });
    expect(row).not.toHaveAttribute("aria-current");
    await userEvent.click(within(row).getByRole("button", { name: /Поездка в Китай/ }));

    expect(switchWorkspace).toHaveBeenCalledWith("2");
  });

  it("кнопка-иконка «Создать воркспейс» находится в шапке карточки и открывает форму создания", async () => {
    const { wrapper } = setup(handle(WORKSPACES_PAGE));
    render(<WorkspacesSection />, { wrapper });
    await screen.findByText("Личное");

    const heading = screen.getByRole("heading", { name: "Воркспейсы" });
    const createButton = screen.getByRole("button", { name: "Создать воркспейс" });
    expect(createButton).toHaveAttribute("title", "Создать воркспейс");
    expect(createButton.closest(".ant-card-head")).toBe(heading.closest(".ant-card-head"));

    await userEvent.click(createButton);

    expect(await screen.findByLabelText("Название")).toHaveValue("");
  });

  it("«Переименовать» открывает форму с предзаполненным названием", async () => {
    const switchWorkspace = vi.fn();
    const { wrapper } = setup(handle(WORKSPACES_PAGE), switchWorkspace);
    render(<WorkspacesSection />, { wrapper });

    const row = await screen.findByRole("group", { name: "Поездка в Китай" });
    await userEvent.click(within(row).getByRole("button", { name: "Переименовать" }));

    expect(await screen.findByLabelText("Название")).toHaveValue("Поездка в Китай");
    expect(switchWorkspace).not.toHaveBeenCalled();
  });

  it("подтверждение в Popconfirm вызывает DELETE /api/workspaces/{id}", async () => {
    const switchWorkspace = vi.fn();
    const { api, wrapper } = setup(handle(WORKSPACES_PAGE), switchWorkspace);
    render(<WorkspacesSection />, { wrapper });

    const row = await screen.findByRole("group", { name: "Поездка в Китай" });
    await userEvent.click(within(row).getByRole("button", { name: "Удалить" }));
    const popup = await screen.findByRole("tooltip");
    expect(
      within(popup).getByText(/Общие кошельки, их пополнения и ручные фиксации курса сохранятся/),
    ).toBeInTheDocument();
    expect(
      within(popup).getByText(
        /Кошельки с последним подключением и все их данные будут удалены навсегда/,
      ),
    ).toBeInTheDocument();
    await userEvent.click(within(popup).getByRole("button", { name: "Удалить" }));

    await waitFor(() =>
      expect(
        api.requests.some((r) => r.method === "DELETE" && r.path === "/api/workspaces/2"),
      ).toBe(true),
    );
    expect(switchWorkspace).not.toHaveBeenCalled();
  });
});
