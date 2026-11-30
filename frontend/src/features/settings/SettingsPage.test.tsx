import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { FakeApiClient } from "@/test/FakeApiClient";
import { renderApp } from "@/test/renderApp";
import { withSession } from "@/test/session";
import { version } from "../../../package.json";

describe("SettingsPage", () => {
  it("размещает воркспейсы и переход к категориям перед общими настройками", async () => {
    const api = new FakeApiClient(
      withSession(() => ({ items: [], total: 0, limit: 100, offset: 0 })),
    );
    renderApp({ apiClient: api, path: "/settings" });

    const workspaces = await screen.findByRole("heading", { name: "Воркспейсы" });
    const general = screen.getByRole("heading", { name: "Общие" });
    const categories = screen.getByRole("button", { name: "Категории" });
    const createWorkspace = screen.getByRole("button", { name: "Создать воркспейс" });
    expect(categories.parentElement).toBe(createWorkspace.parentElement);
    expect(workspaces.compareDocumentPosition(categories)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    expect(categories.compareDocumentPosition(general)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    expect(screen.getByRole("button", { name: "Сменить пароль" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Выйти" })).toBeInTheDocument();
    expect(screen.getAllByRole("radio")).toHaveLength(3);
    expect(screen.queryByText("Тема", { exact: true })).not.toBeInTheDocument();
    expect(screen.getByText(`Версия ${version}`)).toBeInTheDocument();

    await userEvent.click(categories);

    expect(await screen.findByRole("heading", { name: "Категории" })).toBeInTheDocument();
  });
});
