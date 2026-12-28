import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { FakeApiClient } from "@/test/FakeApiClient";
import { renderApp } from "@/test/renderApp";
import { withSession } from "@/test/session";
import { version } from "../../../../package.json";
import styles from "./SettingsPage.module.css";

const installState = vi.hoisted(() => ({
  value: { canInstall: false, install: async () => true, isStandalone: false, isIos: false },
}));

vi.mock("@/hooks/useInstallPrompt", () => ({
  useInstallPrompt: () => installState.value,
}));

function renderSettings() {
  const api = new FakeApiClient(
    withSession(() => ({ items: [], total: 0, limit: 100, offset: 0 })),
  );
  return renderApp({ apiClient: api, path: "/settings" });
}

describe("SettingsPage", () => {
  beforeEach(() => {
    installState.value = {
      canInstall: false,
      install: async () => true,
      isStandalone: false,
      isIos: false,
    };
  });

  it("размещает кнопку «+» в шапке «Воркспейсы» и переходы «Кошельки» и «Категории» под списком", async () => {
    renderSettings();

    const workspaces = await screen.findByRole("heading", { name: "Воркспейсы" });
    const general = screen.getByRole("heading", { name: "Общие" });
    const createWorkspace = screen.getByRole("button", { name: "Создать воркспейс" });
    const wallets = screen.getByRole("button", { name: "Кошельки" });
    const categories = screen.getByRole("button", { name: "Категории" });
    const products = screen.getByRole("button", { name: "Товары" });

    expect(createWorkspace.closest(".ant-card-head")).toBe(workspaces.closest(".ant-card-head"));
    expect(wallets.parentElement).toBe(categories.parentElement);
    expect(categories.parentElement).toBe(products.parentElement);
    expect(wallets.compareDocumentPosition(categories)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    expect(categories.compareDocumentPosition(products)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    expect(workspaces.compareDocumentPosition(wallets)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    expect(categories.compareDocumentPosition(general)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    expect(screen.getByText(`Версия ${version}`)).toBeInTheDocument();

    await userEvent.click(categories);
    expect(await screen.findByRole("heading", { name: "Категории" })).toBeInTheDocument();
  });

  it("кнопка «Кошельки» открывает раздел кошельков", async () => {
    renderSettings();

    await userEvent.click(await screen.findByRole("button", { name: "Кошельки" }));

    expect(await screen.findByRole("heading", { name: "Кошельки" })).toBeInTheDocument();
  });

  it("в блоке «Общие» при доступной установке показывает [Тема | Установить] и [Сменить пароль | Выйти]", async () => {
    installState.value = {
      canInstall: true,
      install: async () => true,
      isStandalone: false,
      isIos: false,
    };
    renderSettings();

    const themeGroup = await screen.findByRole("radiogroup", { name: "Тема оформления" });
    const installButton = screen.getByRole("button", { name: "Установить" });
    const changePassword = screen.getByRole("button", { name: "Сменить пароль" });
    const logout = screen.getByRole("button", { name: "Выйти" });

    expect(screen.queryByText("Тема", { exact: true })).not.toBeInTheDocument();
    expect(screen.getAllByRole("radio")).toHaveLength(3);
    expect(themeGroup.parentElement).toHaveClass(styles.theme!);
    expect(themeGroup.parentElement).not.toHaveClass(styles.themeFull!);
    expect(themeGroup.compareDocumentPosition(installButton)).toBe(
      Node.DOCUMENT_POSITION_FOLLOWING,
    );
    expect(installButton.compareDocumentPosition(changePassword)).toBe(
      Node.DOCUMENT_POSITION_FOLLOWING,
    );
    expect(changePassword.compareDocumentPosition(logout)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
  });

  it.each([
    ["в режиме standalone", { isStandalone: true, canInstall: true, isIos: true }],
    ["при недоступности установки", { isStandalone: false, canInstall: false, isIos: false }],
  ])("растягивает переключатель темы на оба столбца %s", async (_label, overrides) => {
    installState.value = {
      install: async () => true,
      ...overrides,
    };
    renderSettings();

    const themeGroup = await screen.findByRole("radiogroup", { name: "Тема оформления" });
    expect(themeGroup.parentElement).toHaveClass(styles.themeFull!);
    expect(screen.queryByRole("button", { name: "Установить" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Сменить пароль" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Выйти" })).toBeInTheDocument();
  });
});
