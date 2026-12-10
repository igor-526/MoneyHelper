import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { FakeApiClient } from "@/test/FakeApiClient";
import { renderApp } from "@/test/renderApp";
import { withSession } from "@/test/session";

const EMPTY_PAGE = { items: [], total: 0, limit: 100, offset: 0 };
const api = () => new FakeApiClient(withSession(() => EMPTY_PAGE));

describe("адаптивный layout", () => {
  it("на телефоне: нижняя панель навигации, верхней навигации нет", async () => {
    renderApp({ apiClient: api(), mobile: true });
    expect(await screen.findByTestId("mobile-shell")).toBeInTheDocument();
    expect(screen.queryByTestId("desktop-shell")).not.toBeInTheDocument();
    expect(screen.getAllByRole("navigation", { name: "Основная навигация" })).toHaveLength(1);
  });

  it("на широком экране: верхняя навигация, нижней панели нет", async () => {
    renderApp({ apiClient: api(), mobile: false });
    expect(await screen.findByTestId("desktop-shell")).toBeInTheDocument();
    expect(screen.queryByTestId("mobile-shell")).not.toBeInTheDocument();
  });

  it("нижняя панель содержит не более 5 пунктов", async () => {
    const { navItems } = await import("../navItems");
    expect(navItems.length).toBeLessThanOrEqual(5);
  });

  it("навигация: ровно четыре пункта «Операции», «Курс», «Аналитика», «Настройки»", async () => {
    const { navItems } = await import("../navItems");
    expect(navItems.map((item) => item.label)).toEqual([
      "Операции",
      "Курс",
      "Аналитика",
      "Настройки",
    ]);
  });

  it.each([
    ["на телефоне", true],
    ["на широком экране", false],
  ])("%s в навигации нет пунктов «Главная» и «Кошельки»", async (_name, mobile) => {
    renderApp({ apiClient: api(), mobile });
    await screen.findByTestId(mobile ? "mobile-shell" : "desktop-shell");
    expect(screen.queryByText("Главная")).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Кошельки/ })).not.toBeInTheDocument();
    for (const label of ["Операции", "Курс", "Аналитика", "Настройки"]) {
      expect(screen.getByRole("link", { name: new RegExp(label) })).toBeInTheDocument();
    }
  });

  it("контент на телефоне лежит в main, отдельном от фиксированной панели", async () => {
    renderApp({ apiClient: api(), mobile: true });
    const main = await screen.findByRole("main");
    expect(main).toBeInTheDocument();
    expect(main).not.toContainElement(screen.getByRole("navigation"));
  });

  it("пункт «Операции» активен на /transactions", async () => {
    const { activeNavKey } = await import("../navItems");
    expect(activeNavKey("/transactions")).toBe("transactions");
  });

  it("переход на /transactions рендерит раздел операций", async () => {
    renderApp({ apiClient: api(), path: "/transactions" });
    expect(await screen.findByRole("heading", { name: "Операции" })).toBeInTheDocument();
  });

  it("переход на /wallets рендерит раздел кошельков", async () => {
    renderApp({ apiClient: api(), path: "/wallets" });
    expect(await screen.findByRole("heading", { name: "Кошельки" })).toBeInTheDocument();
  });

  it("отдельный пункт навигации, ведущий на /transfers, отсутствует", async () => {
    const { navItems } = await import("../navItems");
    expect(navItems.some((item) => item.path === "/transfers")).toBe(false);
  });

  it("переход на /transfers показывает страницу 404", async () => {
    renderApp({ apiClient: api(), path: "/transfers" });
    expect(await screen.findByText("Страница не найдена")).toBeInTheDocument();
  });

  it("пункт «Курс» расположен между «Операциями» и «Аналитикой», а «Аналитика» — перед «Настройками»", async () => {
    const { navItems } = await import("../navItems");
    const labels = navItems.map((item) => item.label);
    expect(labels.indexOf("Курс")).toBe(labels.indexOf("Операции") + 1);
    expect(labels.indexOf("Аналитика")).toBe(labels.indexOf("Курс") + 1);
    expect(labels.indexOf("Настройки")).toBe(labels.indexOf("Аналитика") + 1);
  });

  it("пункт «Аналитика» активен на /analytics", async () => {
    const { activeNavKey } = await import("../navItems");
    expect(activeNavKey("/analytics")).toBe("analytics");
  });

  it("переход на /analytics рендерит раздел аналитики", async () => {
    renderApp({ apiClient: api(), path: "/analytics" });
    expect(await screen.findByRole("heading", { name: "Аналитика" })).toBeInTheDocument();
  });

  it("перенаправляет /exchange-rates/fixed-rates на /exchange-rates?tab=fixed-rates с заменой истории", async () => {
    const { router } = renderApp({ apiClient: api(), path: "/exchange-rates/fixed-rates" });

    expect(await screen.findByRole("heading", { name: "Курс" })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/exchange-rates");
    expect(router.state.location.search).toBe("?tab=fixed-rates");
    expect(screen.getByRole("radio", { name: "Ручные курсы" })).toBeChecked();
  });
});
