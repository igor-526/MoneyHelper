import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { describe, expect, it } from "vitest";
import { ProductGroupPicker } from "./index";
import { createCatalog } from "@/features/products/app/catalogFixture";
import { WorkspaceContext } from "@/features/workspaces/hooks/WorkspaceContext";
import { ApiClientProvider } from "@/api";
import { createQueryClient } from "@/app/createQueryClient";
import { ToastProvider } from "@/app/ToastProvider";
import { DESKTOP_QUERY } from "@/hooks/useIsMobile";
import { FakeApiClient } from "@/test/FakeApiClient";
import { setMedia } from "@/test/matchMedia";
import { createToastSpy } from "@/test/toastSpy";
import { RECENT_PRODUCT_GROUPS_KEY } from "@/features/products/services/recentGroups";

const WORKSPACE_ID = "workspace-1";

function renderPicker(
  props: Partial<React.ComponentProps<typeof ProductGroupPicker>> = {},
  options: Parameters<typeof createCatalog>[1] = {},
) {
  const api = new FakeApiClient(createCatalog(WORKSPACE_ID, options));
  const client = createQueryClient(createToastSpy());
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>
      <ApiClientProvider client={api}>
        <WorkspaceContext.Provider value={WORKSPACE_ID}>
          <ToastProvider>{children}</ToastProvider>
        </WorkspaceContext.Provider>
      </ApiClientProvider>
    </QueryClientProvider>
  );
  render(
    <ProductGroupPicker
      open
      title="В группу"
      selectable="products-and-groups"
      onClose={() => {}}
      onConfirm={() => {}}
      {...props}
    />,
    { wrapper },
  );
  return { api };
}

const groups = [
  { id: "g-dairy", name: "Молочное" },
  { id: "g-milk", name: "Молоко" },
  { id: "g-bread", name: "Хлеб" },
];

describe("окно выбора товаров и групп", () => {
  it("экспортируется для аналитики", () => {
    expect(ProductGroupPicker).toBeTypeOf("function");
  });

  it("ищет группы со значком и путём и не даёт выбрать предка", async () => {
    setMedia(DESKTOP_QUERY, true);
    renderPicker(
      { selectable: "products-and-groups", cycleParentId: "g-milk" },
      {
        groups,
        products: [{ id: "p-milk", name: "Молоко 3,2%" }],
        groupLinks: [["g-dairy", "g-milk"]],
      },
    );
    const dialog = await screen.findByRole("dialog", { name: "В группу" });
    expect(dialog.className).toContain("ant-modal");
    await waitFor(() =>
      expect(screen.getByRole("checkbox", { name: "Выбрать «Хлеб»" })).toBeEnabled(),
    );
    expect(screen.getByRole("checkbox", { name: "Выбрать «Молочное»" })).toBeDisabled();
    expect(screen.getByText("Создаст цикл")).toBeInTheDocument();
    await userEvent.type(
      within(dialog).getByRole("textbox", { name: "Поиск товаров и групп" }),
      "мол",
    );
    expect((await screen.findAllByRole("img", { name: "Группа" })).length).toBeGreaterThan(0);
    expect(await screen.findByText("Молоко 3,2%")).toBeInTheDocument();
    expect(await screen.findByText("Корневая группа")).toBeInTheDocument();
    expect(await screen.findByText("Текущая группа")).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "Выбрать «Молоко»" })).toBeDisabled();
  });

  it("на телефоне открывается снизу", async () => {
    setMedia(DESKTOP_QUERY, false);
    renderPicker({ selectable: "groups" }, { groups: [{ id: "g-bread", name: "Хлеб" }] });
    const dialog = await screen.findByRole("dialog", { name: "В группу" });
    expect(dialog.closest(".ant-drawer-bottom")).not.toBeNull();
  });

  it("создаёт группу из строки поиска и сразу выбирает её", async () => {
    setMedia(DESKTOP_QUERY, true);
    const { api } = renderPicker({ selectable: "groups" }, { groups: [] });
    const dialog = await screen.findByRole("dialog", { name: "В группу" });
    await userEvent.type(
      within(dialog).getByRole("textbox", { name: "Поиск товаров и групп" }),
      "Кефир",
    );
    await userEvent.click(screen.getByRole("button", { name: "Создать группу «Кефир»" }));
    expect(await screen.findByText("Выбрано: 1")).toBeInTheDocument();
    expect(api.requests.some((request) => request.method === "POST" && request.body)).toBe(true);
    const created = api.requests.find((request) => request.method === "POST");
    expect(created?.body).toEqual({ name: "Кефир" });
  });

  it("не показывает создание группы, если оно запрещено", async () => {
    setMedia(DESKTOP_QUERY, true);
    renderPicker(
      { selectable: "products-and-groups", allowCreateGroup: false },
      { groups: [{ id: "g-bread", name: "Хлеб" }] },
    );
    const dialog = await screen.findByRole("dialog", { name: "В группу" });
    await userEvent.type(
      within(dialog).getByRole("textbox", { name: "Поиск товаров и групп" }),
      "Кефир",
    );
    expect(
      screen.queryByRole("button", { name: "Создать группу «Кефир»" }),
    ).not.toBeInTheDocument();
  });

  it("показывает недавние группы с устройства", async () => {
    window.localStorage.setItem(
      RECENT_PRODUCT_GROUPS_KEY,
      JSON.stringify([{ id: "g-bread", name: "Хлеб" }]),
    );
    setMedia(DESKTOP_QUERY, true);
    renderPicker({ selectable: "groups" }, { groups: [{ id: "g-bread", name: "Хлеб" }] });
    expect(await screen.findByRole("region", { name: "Недавние" })).toBeInTheDocument();
    expect(screen.getAllByText("Хлеб").length).toBeGreaterThan(0);
  });
});
