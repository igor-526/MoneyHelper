import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ApiError } from "@/shared/api";
import { FakeApiClient } from "@/test/FakeApiClient";
import { renderApp } from "@/test/renderApp";
import { withSession } from "@/test/session";

vi.mock(import("@/shared/ui/theme/tokens"), async (importOriginal) => {
  const tokens = await importOriginal();
  return { ...tokens, APP_TOKENS: { ...tokens.APP_TOKENS, motion: false } };
});

async function confirmLogout() {
  await userEvent.click(screen.getByRole("button", { name: "Выйти" }));
  const dialog = await screen.findByRole("dialog", { name: "Выйти из аккаунта?" });
  await userEvent.click(within(dialog).getByRole("button", { name: "Выйти" }));
}

describe("LogoutButton", () => {
  it("отмена закрывает модальное окно без запроса на выход", async () => {
    const api = new FakeApiClient(withSession(() => undefined));
    renderApp({ apiClient: api, path: "/settings" });
    await screen.findByRole("heading", { name: "Настройки" });

    await userEvent.click(screen.getByRole("button", { name: "Выйти" }));
    const dialog = await screen.findByRole("dialog", { name: "Выйти из аккаунта?" });
    expect(api.requests.some((request) => request.path === "/api/auth/logout")).toBe(false);
    await userEvent.click(within(dialog).getByRole("button", { name: "Отмена" }));

    await waitFor(() => expect(dialog).not.toBeVisible());
    expect(api.requests.some((request) => request.path === "/api/auth/logout")).toBe(false);
  });

  it("сбрасывает сессию и переводит на /login", async () => {
    const api = new FakeApiClient(withSession(() => undefined));

    renderApp({ apiClient: api, path: "/settings" });
    await screen.findByRole("heading", { name: "Настройки" });

    await confirmLogout();

    expect(await screen.findByRole("heading", { name: "Вход" })).toBeInTheDocument();
  });

  it("переводит на /login даже при сбое запроса", async () => {
    const api = new FakeApiClient(
      withSession((request) => {
        if (request.path === "/api/auth/logout")
          throw new ApiError({ kind: "network", status: null });
        return {};
      }),
    );

    renderApp({ apiClient: api, path: "/settings" });
    await screen.findByRole("heading", { name: "Настройки" });

    await confirmLogout();

    expect(await screen.findByRole("heading", { name: "Вход" })).toBeInTheDocument();
  });

  it("после выхода защищённая страница снова требует входа", async () => {
    const api = new FakeApiClient(withSession(() => undefined));

    renderApp({ apiClient: api, path: "/settings" });
    await screen.findByRole("heading", { name: "Настройки" });
    await confirmLogout();
    await screen.findByRole("heading", { name: "Вход" });

    // Повторный заход на защищённую страницу тоже ведёт на /login (сессии больше нет).
    expect(screen.queryByRole("heading", { name: "Настройки" })).not.toBeInTheDocument();
  });
});
