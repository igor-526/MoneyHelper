import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { describe, expect, it } from "vitest";
import { WorkspaceContext } from "@/features/workspaces/hooks/WorkspaceContext";
import { ApiError, ApiClientProvider } from "@/api";
import { createQueryClient } from "@/app/createQueryClient";
import { ToastProvider } from "@/app/ToastProvider";
import { type FakeHandler, FakeApiClient } from "@/test/FakeApiClient";
import { createToastSpy } from "@/test/toastSpy";
import { WalletsPage } from "./WalletsPage";

const TEST_WORKSPACE_ID = "workspace-1";

const CURRENCIES_PAGE = {
  items: [
    { id: "1", code: "USD", name: "Доллар США", decimal_places: 2 },
    { id: "2", code: "RUB", name: "Российский рубль", decimal_places: 2 },
  ],
  total: 2,
  limit: 100,
  offset: 0,
};

function walletsPage(items: unknown[]) {
  return { items, total: items.length, limit: 100, offset: 0 };
}

const WALLETS = [
  {
    id: "1",
    name: "Наличные",
    icon: "wallet",
    currency_id: "1",
    workspace_count: 1,
    auto_topup_category_id: null,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: null,
  },
  {
    id: "2",
    name: "Карта",
    icon: "credit-card",
    currency_id: "2",
    workspace_count: 1,
    auto_topup_category_id: null,
    created_at: "2026-01-02T00:00:00Z",
    updated_at: null,
  },
];

function setup(handler: FakeHandler) {
  const api = new FakeApiClient((request) => {
    if (request.path === "/api/currencies") return CURRENCIES_PAGE;
    if (request.path === `/api/workspaces/${TEST_WORKSPACE_ID}/wallets/available`) {
      return walletsPage([]);
    }
    return handler(request);
  });
  const toast = createToastSpy();
  const client = createQueryClient(toast);
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>
      <ApiClientProvider client={api}>
        <WorkspaceContext.Provider value={TEST_WORKSPACE_ID}>
          <ToastProvider>{children}</ToastProvider>
        </WorkspaceContext.Provider>
      </ApiClientProvider>
    </QueryClientProvider>
  );
  return { api, toast, wrapper };
}

describe("WalletsPage", () => {
  it("загрузка и рендер заголовка, сдвоенной кнопки и карточек с одним чипом валюты", async () => {
    const { wrapper } = setup(() => walletsPage(WALLETS));
    render(<WalletsPage />, { wrapper });

    expect(await screen.findByText("Наличные")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Кошельки" })).toBeInTheDocument();
    expect(screen.getByText("Карта")).toBeInTheDocument();
    expect(screen.getAllByText("USD")).toHaveLength(1);
    expect(screen.getAllByText("RUB")).toHaveLength(1);

    const createButtons = screen.getAllByRole("button", { name: "Создать кошелёк" });
    expect(createButtons).toHaveLength(1);
    expect(createButtons[0]).toHaveClass("ant-btn-primary");

    const menuButton = screen.getByRole("button", { name: "Дополнительные действия" });
    expect(menuButton).toHaveClass("ant-btn-default");
    expect(menuButton).not.toHaveClass("ant-btn-primary");
    expect(menuButton).toHaveAttribute("aria-haspopup", "menu");
    expect(
      screen.queryByRole("button", { name: "Подключить существующий кошелёк" }),
    ).not.toBeInTheDocument();
  });

  it("пустой список сохраняет заголовок и сдвоенную кнопку без дублирующих кнопок в EmptyState", async () => {
    const { wrapper } = setup(() => walletsPage([]));
    render(<WalletsPage />, { wrapper });

    expect(await screen.findByText("Кошельков пока нет")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Кошельки" })).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Создать кошелёк" })).toHaveLength(1);
    expect(
      screen.queryByRole("button", { name: "Подключить существующий кошелёк" }),
    ).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Создать кошелёк" }));
    expect(await screen.findByLabelText("Название")).toHaveValue("");
  });

  it("выпадающее меню сдвоенной кнопки открывает форму подключения существующего кошелька", async () => {
    const { wrapper } = setup(() => walletsPage([]));
    render(<WalletsPage />, { wrapper });
    await screen.findByText("Кошельков пока нет");

    await userEvent.click(screen.getByRole("button", { name: "Дополнительные действия" }));
    await userEvent.click(await screen.findByText("Подключить существующий кошелёк"));

    expect(
      await screen.findByRole("dialog", { name: "Подключить существующий кошелёк" }),
    ).toBeInTheDocument();
  });

  it("кнопка «Создать кошелёк» и «Редактировать» карточки открывают форму с ожидаемыми пропами", async () => {
    const { wrapper } = setup(() => walletsPage(WALLETS));
    render(<WalletsPage />, { wrapper });
    await screen.findByText("Наличные");

    await userEvent.click(screen.getByRole("button", { name: "Создать кошелёк" }));
    expect(await screen.findByLabelText("Название")).toHaveValue("");
    await userEvent.click(screen.getByRole("button", { name: "Close" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());

    const [editButton] = screen.getAllByRole("button", { name: "Редактировать" });
    await userEvent.click(editButton as HTMLElement);
    expect(await screen.findByLabelText("Название")).toHaveValue("Наличные");
  });

  it("ошибка загрузки показывает toast (общий обработчик)", async () => {
    const { toast, wrapper } = setup(() => {
      throw new ApiError({ kind: "not_found", status: 404, detail: "Не найдено" });
    });
    render(<WalletsPage />, { wrapper });

    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Не найдено"));
  });
});
