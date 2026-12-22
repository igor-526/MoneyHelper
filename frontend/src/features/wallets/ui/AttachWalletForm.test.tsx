import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { WorkspaceContext } from "@/features/workspaces/hooks/WorkspaceContext";
import { ApiClientProvider, ApiError } from "@/api";
import { createQueryClient } from "@/app/createQueryClient";
import { ToastProvider } from "@/app/ToastProvider";
import { type FakeHandler, FakeApiClient } from "@/test/FakeApiClient";
import { createToastSpy } from "@/test/toastSpy";
import { AttachWalletForm } from "./AttachWalletForm";

const TEST_WORKSPACE_ID = "ws-2";

const CURRENCIES = {
  items: [
    { id: "cur-rub", code: "RUB", name: "Российский рубль", decimal_places: 2 },
    { id: "cur-cny", code: "CNY", name: "Китайский юань", decimal_places: 2 },
  ],
  total: 2,
  limit: 100,
  offset: 0,
};

const WORKSPACES = {
  items: [
    {
      id: TEST_WORKSPACE_ID,
      name: "Поездка",
      currency_id: "cur-rub",
      created_at: "2026-12-01T00:00:00Z",
      updated_at: null,
    },
  ],
  total: 1,
  limit: 100,
  offset: 0,
};

const INCOME_CATEGORIES = {
  items: [
    {
      id: "cat-inc-2",
      name: "Автопополнение",
      type: "income",
      icon: "wallet",
      parent_id: null,
      created_at: "2026-12-01T00:00:00Z",
      updated_at: null,
    },
  ],
  total: 1,
  limit: 100,
  offset: 0,
};

const AVAILABLE_WALLETS = {
  items: [
    {
      id: "w-cny",
      name: "Alipay",
      icon: "wallet",
      currency_id: "cur-cny",
      auto_topup_category_id: null,
      workspace_count: 1,
      created_at: "2026-12-01T00:00:00Z",
      updated_at: null,
    },
    {
      id: "w-rub",
      name: "Наличные",
      icon: "banknote",
      currency_id: "cur-rub",
      auto_topup_category_id: null,
      workspace_count: 1,
      created_at: "2026-12-02T00:00:00Z",
      updated_at: null,
    },
  ],
  total: 2,
  limit: 100,
  offset: 0,
};

function setup(override?: FakeHandler) {
  const api = new FakeApiClient((req) => {
    if (override) {
      const result = override(req);
      if (result !== undefined) return result;
    }
    if (req.path === "/api/currencies") return CURRENCIES;
    if (req.path === "/api/workspaces") return WORKSPACES;
    if (req.path === `/api/workspaces/${TEST_WORKSPACE_ID}/categories`) return INCOME_CATEGORIES;
    if (req.path === `/api/workspaces/${TEST_WORKSPACE_ID}/wallets/available`) {
      return AVAILABLE_WALLETS;
    }
    if (
      req.method === "POST" &&
      req.path === `/api/workspaces/${TEST_WORKSPACE_ID}/wallets/attach`
    ) {
      const body = req.body as { wallet_id: string; auto_topup_category_id?: string | null };
      const source = AVAILABLE_WALLETS.items.find((w) => w.id === body.wallet_id);
      return {
        ...source,
        auto_topup_category_id: body.auto_topup_category_id ?? null,
        workspace_count: 2,
      };
    }
    return { items: [], total: 0, limit: 100, offset: 0 };
  });
  const toast = createToastSpy();
  const client = createQueryClient(toast);
  const invalidateSpy = vi.spyOn(client, "invalidateQueries");
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>
      <ApiClientProvider client={api}>
        <WorkspaceContext.Provider value={TEST_WORKSPACE_ID}>
          <ToastProvider>{children}</ToastProvider>
        </WorkspaceContext.Provider>
      </ApiClientProvider>
    </QueryClientProvider>
  );
  return { api, toast, invalidateSpy, wrapper };
}

describe("AttachWalletForm", () => {
  it("подключает валютный кошелёк с локальной категорией автопополнения и обновляет кэши", async () => {
    const { api, invalidateSpy, wrapper } = setup();
    const onClose = vi.fn();
    const onAttached = vi.fn();
    render(<AttachWalletForm onClose={onClose} onAttached={onAttached} />, { wrapper });

    const walletSelect = await screen.findByLabelText("Кошелёк");
    await userEvent.click(walletSelect);
    await userEvent.click(await screen.findByText("Alipay (CNY)"));

    const categorySelect = await screen.findByLabelText("Категория автопополнения");
    await userEvent.click(categorySelect);
    await userEvent.click(await screen.findByText("Автопополнение"));

    await userEvent.click(screen.getByRole("button", { name: "Подключить" }));

    await waitFor(() => expect(onClose).toHaveBeenCalled());
    const post = api.requests.find(
      (r) =>
        r.method === "POST" && r.path === `/api/workspaces/${TEST_WORKSPACE_ID}/wallets/attach`,
    );
    expect(post?.body).toEqual({
      wallet_id: "w-cny",
      auto_topup_category_id: "cat-inc-2",
    });
    expect(onAttached).toHaveBeenCalledWith(
      expect.objectContaining({ id: "w-cny", workspace_count: 2 }),
    );
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["wallets"] });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["available-wallets"] });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["analytics"] });
  });

  it("не показывает поле автопополнения для кошелька в основной валюте воркспейса", async () => {
    const { api, wrapper } = setup();
    const onClose = vi.fn();
    render(<AttachWalletForm onClose={onClose} />, { wrapper });

    const walletSelect = await screen.findByLabelText("Кошелёк");
    await userEvent.click(walletSelect);
    await userEvent.click(await screen.findByText("Наличные (RUB)"));

    expect(screen.queryByLabelText("Категория автопополнения")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Подключить" }));

    await waitFor(() => expect(onClose).toHaveBeenCalled());
    const post = api.requests.find((r) => r.method === "POST");
    expect(post?.body).toEqual({ wallet_id: "w-rub" });
  });

  it("при пустом списке доступных кошельков показывает «Нет доступных кошельков» и блокирует кнопку", async () => {
    const { wrapper } = setup((req) => {
      if (req.path === `/api/workspaces/${TEST_WORKSPACE_ID}/wallets/available`) {
        return { items: [], total: 0, limit: 100, offset: 0 };
      }
      return undefined;
    });
    render(<AttachWalletForm onClose={vi.fn()} />, { wrapper });

    const walletSelect = await screen.findByLabelText("Кошелёк");
    await userEvent.click(walletSelect);
    expect(await screen.findByText("Нет доступных кошельков")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Подключить" })).toBeDisabled();
  });

  it("при 409 на подключении показывает сообщение об ошибке и обновляет кэши", async () => {
    const { invalidateSpy, wrapper } = setup((req) => {
      if (
        req.method === "POST" &&
        req.path === `/api/workspaces/${TEST_WORKSPACE_ID}/wallets/attach`
      ) {
        throw new ApiError({
          kind: "conflict",
          status: 409,
          detail: "Кошелёк уже подключён к воркспейсу",
        });
      }
      return undefined;
    });
    const onClose = vi.fn();
    render(<AttachWalletForm onClose={onClose} />, { wrapper });

    const walletSelect = await screen.findByLabelText("Кошелёк");
    await userEvent.click(walletSelect);
    await userEvent.click(await screen.findByText("Alipay (CNY)"));
    await userEvent.click(screen.getByRole("button", { name: "Подключить" }));

    expect(await screen.findByText("Кошелёк уже подключён к воркспейсу")).toBeInTheDocument();
    expect(onClose).not.toHaveBeenCalled();
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["available-wallets"] });
  });
});
