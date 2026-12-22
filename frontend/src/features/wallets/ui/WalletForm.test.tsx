import { QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { WorkspaceContext } from "@/features/workspaces/hooks/WorkspaceContext";
import { ApiError, ApiClientProvider } from "@/api";
import { createQueryClient } from "@/app/createQueryClient";
import { ToastProvider } from "@/app/ToastProvider";
import { DESKTOP_QUERY } from "@/hooks/useIsMobile";
import { type FakeHandler, FakeApiClient } from "@/test/FakeApiClient";
import { createToastSpy } from "@/test/toastSpy";
import { setMedia } from "@/test/matchMedia";
import type { Wallet } from "@/types/api/wallets";
import { WalletForm } from "./WalletForm";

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

const WALLET: Wallet = {
  id: "5",
  name: "Наличные",
  icon: "wallet",
  currency_id: "1",
  workspace_count: 1,
  auto_topup_category_id: null,
  created_at: "2026-01-01T00:00:00Z",
  updated_at: null,
};

function withCurrencies(handler: FakeHandler): FakeHandler {
  return (request) => {
    if (request.path === "/api/currencies") return CURRENCIES_PAGE;
    if (request.path === "/api/workspaces")
      return {
        ...CURRENCIES_PAGE,
        items: [
          {
            id: TEST_WORKSPACE_ID,
            name: "Личное",
            currency_id: "2",
            created_at: WALLET.created_at,
            updated_at: null,
          },
        ],
        total: 1,
      };
    if (request.path.endsWith("/categories"))
      return {
        ...CURRENCIES_PAGE,
        items: [
          {
            id: "income-1",
            type: "income",
            name: "Конвертация",
            icon: "wallet",
            parent_id: null,
            created_at: WALLET.created_at,
            updated_at: null,
          },
        ],
        total: 1,
      };
    return handler(request);
  };
}

/** Настоящий `ToastProvider`, чтобы проверять видимые уведомления, как использует их компонент. */
function setup(handler: FakeHandler) {
  const api = new FakeApiClient(withCurrencies(handler));
  const client = createQueryClient(createToastSpy());
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>
      <ApiClientProvider client={api}>
        <WorkspaceContext.Provider value={TEST_WORKSPACE_ID}>
          <ToastProvider>{children}</ToastProvider>
        </WorkspaceContext.Provider>
      </ApiClientProvider>
    </QueryClientProvider>
  );
  return { api, wrapper };
}

async function selectIcon(name: string) {
  await userEvent.click(screen.getByRole("button", { name: "Иконка не выбрана" }));
  await userEvent.click(await screen.findByRole("option", { name }));
}

async function selectCurrency(label: string) {
  await userEvent.click(screen.getByRole("combobox"));
  await userEvent.click(await screen.findByText(label));
}

describe("WalletForm", () => {
  it("создание: успех добавляет кошелёк и закрывает форму", async () => {
    const CREATED = {
      id: "9",
      name: "Новый кошелёк",
      icon: "wallet",
      currency_id: "1",
      workspace_count: 1,
      auto_topup_category_id: null,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: null,
    };
    const { api, wrapper } = setup(() => CREATED);
    const onClose = vi.fn();
    render(<WalletForm open onClose={onClose} />, { wrapper });

    await userEvent.type(screen.getByLabelText("Название"), "Новый кошелёк");
    await selectIcon("wallet");
    await selectCurrency("USD — Доллар США");
    await userEvent.click(screen.getByRole("button", { name: "Создать" }));

    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(api.requests.at(-1)).toMatchObject({
      method: "POST",
      path: `/api/workspaces/${TEST_WORKSPACE_ID}/wallets`,
      body: { name: "Новый кошелёк", icon: "wallet", currency_id: "1" },
    });
    expect(await screen.findByText("Кошелёк создан")).toBeInTheDocument();
  });

  it("редактирование: поля предзаполнены, успех обновляет кошелёк", async () => {
    const UPDATED = { ...WALLET, name: "Обновлённый" };
    const { api, wrapper } = setup(() => UPDATED);
    const onClose = vi.fn();
    render(<WalletForm open wallet={WALLET} onClose={onClose} />, { wrapper });

    expect(screen.getByLabelText("Название")).toHaveValue("Наличные");
    expect(document.querySelector('[data-icon="wallet"]')).toBeInTheDocument();
    expect(await screen.findByText("USD — Доллар США")).toBeInTheDocument();

    await userEvent.clear(screen.getByLabelText("Название"));
    await userEvent.type(screen.getByLabelText("Название"), "Обновлённый");
    await userEvent.click(screen.getByRole("button", { name: "Сохранить" }));

    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(api.requests.at(-1)).toMatchObject({
      method: "PUT",
      path: `/api/workspaces/${TEST_WORKSPACE_ID}/wallets/5`,
      body: { name: "Обновлённый", icon: "wallet", currency_id: "1" },
    });
    expect(await screen.findByText("Кошелёк обновлён")).toBeInTheDocument();
  });

  it("валюта не выбрана: запрос не выполняется, у поля сообщение", async () => {
    const { api, wrapper } = setup(() => ({}));
    render(<WalletForm open onClose={vi.fn()} />, { wrapper });

    await userEvent.type(screen.getByLabelText("Название"), "Без валюты");
    await selectIcon("wallet");
    await userEvent.click(screen.getByRole("button", { name: "Создать" }));

    expect(await screen.findByText("Выберите валюту")).toBeInTheDocument();
    expect(api.requests.some((r) => r.method === "POST")).toBe(false);
  });

  it("409 при смене валюты кошелька с операциями: сообщение у поля и в toast, форма открыта", async () => {
    const DETAIL = "Нельзя изменить валюту кошелька, у которого есть операции";
    const { wrapper } = setup(() => {
      throw new ApiError({ kind: "conflict", status: 409, detail: DETAIL });
    });
    const onClose = vi.fn();
    render(<WalletForm open wallet={WALLET} onClose={onClose} />, { wrapper });

    await screen.findByText("USD — Доллар США");
    await selectCurrency("RUB — Российский рубль");
    await userEvent.click(screen.getByRole("button", { name: "Сохранить" }));

    await waitFor(() => expect(screen.getAllByText(DETAIL)).toHaveLength(2));
    expect(onClose).not.toHaveBeenCalled();
  });

  it("ошибка валидации по полю остаётся в форме и не закрывает её", async () => {
    const { wrapper } = setup(() => {
      throw new ApiError({
        kind: "validation",
        status: 400,
        fieldErrors: { name: ["Название уже используется"] },
      });
    });
    const onClose = vi.fn();
    render(<WalletForm open onClose={onClose} />, { wrapper });

    await userEvent.type(screen.getByLabelText("Название"), "Дубликат");
    await selectIcon("wallet");
    await selectCurrency("USD — Доллар США");
    await userEvent.click(screen.getByRole("button", { name: "Создать" }));

    expect(await screen.findByText("Название уже используется")).toBeInTheDocument();
    expect(onClose).not.toHaveBeenCalled();
  });

  it("на телефоне открывается в Drawer", () => {
    const { wrapper } = setup(() => WALLET);
    render(<WalletForm open onClose={vi.fn()} />, { wrapper });

    expect(document.querySelector(".ant-drawer")).toBeInTheDocument();
    expect(document.querySelector(".ant-modal")).not.toBeInTheDocument();
  });

  it("на широком экране открывается в Modal", () => {
    setMedia(DESKTOP_QUERY, true);
    const { wrapper } = setup(() => WALLET);
    render(<WalletForm open onClose={vi.fn()} />, { wrapper });

    expect(document.querySelector(".ant-modal")).toBeInTheDocument();
    expect(document.querySelector(".ant-drawer")).not.toBeInTheDocument();
  });
});

it("требует категорию дохода для автопополнения в основной валюте", async () => {
  const { api, wrapper } = setup(() => ({ ...WALLET, auto_topup_category_id: "income-1" }));
  const onClose = vi.fn();
  render(<WalletForm open onClose={onClose} />, { wrapper });
  await userEvent.type(screen.getByLabelText("Название"), "Конвертация");
  await selectIcon("wallet");
  await selectCurrency("USD — Доллар США");
  const toggle = screen.getByRole("checkbox", { name: "Автопополнение при расходе" });
  await waitFor(() => expect(toggle).toBeEnabled());
  await userEvent.click(toggle);
  expect(screen.getByText("Валюта пополнения: RUB")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Создать" }));
  expect(await screen.findByText("Выберите категорию дохода")).toBeInTheDocument();
  expect(api.requests.some((request) => request.method === "POST")).toBe(false);
  await userEvent.click(screen.getByRole("combobox", { name: "Категория автопополнения" }));
  // Под нагрузкой полного прогона список ещё анимируется и наследует `pointer-events: none`.
  fireEvent.click(await screen.findByTitle("Конвертация"));
  await userEvent.click(screen.getByRole("button", { name: "Создать" }));
  await waitFor(() => expect(onClose).toHaveBeenCalled());
  expect(api.requests.find((request) => request.method === "POST")?.body).toEqual({
    name: "Конвертация",
    icon: "wallet",
    currency_id: "1",
    auto_topup_category_id: "income-1",
  });
});

it("показывает сохранённую настройку и не позволяет менять валюту", async () => {
  const { wrapper } = setup(() => WALLET);
  render(
    <WalletForm
      open
      wallet={{ ...WALLET, auto_topup_category_id: "income-1" }}
      onClose={vi.fn()}
    />,
    { wrapper },
  );
  expect(await screen.findByText("Категория автопополнения: Конвертация")).toBeInTheDocument();
  expect(screen.getByRole("combobox")).toBeDisabled();
  expect(
    screen.queryByRole("checkbox", { name: "Автопополнение при расходе" }),
  ).not.toBeInTheDocument();
});
