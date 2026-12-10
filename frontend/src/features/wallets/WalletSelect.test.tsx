import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { WorkspaceContext } from "@/features/workspaces/WorkspaceContext";
import { ApiClientProvider } from "@/shared/api";
import { createQueryClient } from "@/shared/errors";
import { ToastProvider } from "@/shared/ui";
import { FakeApiClient } from "@/test/FakeApiClient";
import { createToastSpy } from "@/test/toastSpy";
import { WalletSelect } from "./WalletSelect";

const TEST_WORKSPACE_ID = "ws-2";

describe("WalletSelect", () => {
  it("позволяет подключить существующий кошелёк прямо из селектора и сразу выбирает его", async () => {
    const api = new FakeApiClient((req) => {
      if (req.path === "/api/currencies") {
        return {
          items: [{ id: "cur-rub", code: "RUB", name: "Рубль", decimal_places: 2 }],
          total: 1,
          limit: 100,
          offset: 0,
        };
      }
      if (req.path === "/api/workspaces") {
        return {
          items: [{ id: TEST_WORKSPACE_ID, name: "Поездка", currency_id: "cur-rub" }],
          total: 1,
          limit: 100,
          offset: 0,
        };
      }
      if (req.path === `/api/workspaces/${TEST_WORKSPACE_ID}/wallets/available`) {
        return {
          items: [
            {
              id: "w-shared",
              name: "Общий RUB",
              icon: "wallet",
              currency_id: "cur-rub",
              auto_topup_category_id: null,
              workspace_count: 1,
              created_at: "2026-12-01T00:00:00Z",
              updated_at: null,
            },
          ],
          total: 1,
          limit: 100,
          offset: 0,
        };
      }
      if (
        req.method === "POST" &&
        req.path === `/api/workspaces/${TEST_WORKSPACE_ID}/wallets/attach`
      ) {
        return {
          id: "w-shared",
          name: "Общий RUB",
          icon: "wallet",
          currency_id: "cur-rub",
          auto_topup_category_id: null,
          workspace_count: 2,
          created_at: "2026-12-01T00:00:00Z",
          updated_at: null,
        };
      }
      return { items: [], total: 0, limit: 100, offset: 0 };
    });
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
    const onChange = vi.fn();

    render(<WalletSelect aria-label="Кошелёк операции" options={[]} onChange={onChange} />, {
      wrapper,
    });

    await userEvent.click(screen.getByRole("combobox", { name: "Кошелёк операции" }));
    await userEvent.click(
      await screen.findByRole("button", { name: "Подключить существующий кошелёк" }),
    );

    const walletSelect = await screen.findByLabelText("Кошелёк");
    await userEvent.click(walletSelect);
    await userEvent.click(await screen.findByText("Общий RUB (RUB)"));
    await userEvent.click(screen.getByRole("button", { name: "Подключить" }));

    await waitFor(() =>
      expect(onChange).toHaveBeenCalledWith("w-shared", { value: "w-shared", label: "Общий RUB" }),
    );
  });
});
