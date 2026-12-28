import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { createCatalog } from "./catalogFixture";
import styles from "./ProductsPage.module.css";
import cardStyles from "@/features/products/ui/CatalogCard.module.css";
import { RECENT_PRODUCT_GROUPS_KEY } from "@/features/products/services/recentGroups";
import { FakeApiClient } from "@/test/FakeApiClient";
import { renderApp } from "@/test/renderApp";
import { DEFAULT_WORKSPACE, withSession } from "@/test/session";

const WS = DEFAULT_WORKSPACE.id;

function renderProducts(
  options: Parameters<typeof createCatalog>[1],
  path = "/products",
  mobile = true,
) {
  const catalog = createCatalog(WS, options);
  const api = new FakeApiClient(
    withSession((request) => {
      if (!request.path.startsWith(`/api/workspaces/${WS}`)) {
        return { items: [], total: 0, limit: 100, offset: 0 };
      }
      return catalog(request);
    }),
  );
  return { api, ...renderApp({ apiClient: api, path, mobile }) };
}

const milk = {
  id: "p-milk",
  name: "Молоко 3,2%",
  purchase_count: 2,
  last_purchase_date: "2026-12-28T10:00:00Z",
  last_amount: "40.00",
  last_quantity: "2",
  last_unit: "кг",
  last_currency_code: "CNY",
};

describe("страница товаров", () => {
  it("открывается из настроек и не попадает в нижнюю навигацию", async () => {
    renderProducts({}, "/settings");
    const nav = await screen.findByRole("navigation", { name: "Основная навигация" });
    expect(within(nav).queryByRole("link", { name: /Товары/ })).not.toBeInTheDocument();
    await userEvent.click(await screen.findByRole("button", { name: "Товары" }));
    expect(await screen.findByRole("heading", { name: "Товары" })).toBeInTheDocument();
    expect(screen.getByRole("radiogroup", { name: "Раздел товаров" })).toBeInTheDocument();
  });

  it("показывает пустой список и товар без покупок", async () => {
    const { api } = renderProducts({
      products: [{ id: "p0", name: "Сыр без чека", purchase_count: 0 }, milk],
    });
    expect(await screen.findByText("Сыр без чека")).toBeInTheDocument();
    expect(screen.getByText("0 покупок")).toBeInTheDocument();
    expect(screen.getByText(/20\.00 CNY за кг, 28\.12\.2026/)).toBeInTheDocument();
    expect(api.requests.some((request) => request.query?.ungrouped === true)).toBe(true);

    await userEvent.click(
      within(screen.getByRole("radiogroup", { name: "Раздел товаров" })).getByText("Группы"),
    );
    expect(await screen.findByText("Групп пока нет")).toBeInTheDocument();
  });

  it("показывает пустое состояние, когда все товары в группах", async () => {
    renderProducts({
      products: [milk],
      groups: [{ id: "g1", name: "Продукты" }],
      productLinks: [["g1", "p-milk"]],
    });
    expect(await screen.findByText("Все товары разложены по группам")).toBeInTheDocument();
  });

  it("раскрывает длинное название по нажатию и не выходит за ширину экрана", async () => {
    const name = "Очень длинное наименование товара из чека без переносов по пробелам";
    renderProducts({ products: [{ id: "p-long", name, purchase_count: 0 }] });
    const title = await screen.findByRole("button", { name });
    expect(title).toHaveClass(cardStyles.clamp!);
    expect(screen.getByTestId("products-page")).toHaveClass(styles.page!);
    expect(document.querySelector(".ant-btn-sm")).toBeNull();
    await userEvent.click(title);
    expect(title).toHaveAttribute("aria-expanded", "true");
    expect(title).not.toHaveClass(cardStyles.clamp!);
  });

  it("восстанавливает путь из адреса, возвращается назад и слушает историю браузера", async () => {
    const { router } = renderProducts(
      {
        groups: [
          { id: "g-food", name: "Продукты" },
          { id: "g-dairy", name: "Молочное" },
          { id: "g-breakfast", name: "Завтрак" },
        ],
        products: [milk],
        groupLinks: [
          ["g-food", "g-dairy"],
          ["g-breakfast", "g-dairy"],
        ],
        productLinks: [["g-dairy", "p-milk"]],
      },
      "/products?tab=groups&path=g-food,g-dairy",
    );

    expect(await screen.findByRole("heading", { level: 4, name: "Молочное" })).toBeInTheDocument();
    expect(screen.getByText("Молоко 3,2%")).toBeInTheDocument();
    expect(screen.getByText("Входит также в:")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Завтрак" })).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Назад" }));
    expect(
      await screen.findByRole("button", { name: "Открыть группу Молочное" }),
    ).toBeInTheDocument();
    expect(router.state.location.search).toBe("?tab=groups&path=g-food");

    await userEvent.click(screen.getByRole("button", { name: "Открыть группу Молочное" }));
    expect(await screen.findByText("Молоко 3,2%")).toBeInTheDocument();
    await router.navigate(-1);
    expect(
      await screen.findByRole("button", { name: "Открыть группу Молочное" }),
    ).toBeInTheDocument();
    expect(screen.queryByText("Молоко 3,2%")).not.toBeInTheDocument();
  });

  it("на компьютере добавляет несколько товаров в несколько групп", async () => {
    const { api } = renderProducts(
      {
        products: [
          { id: "p1", name: "Товар 1", purchase_count: 0 },
          { id: "p2", name: "Товар 2", purchase_count: 0 },
          { id: "p3", name: "Товар 3", purchase_count: 0 },
        ],
        groups: [
          { id: "g-a", name: "Альфа" },
          { id: "g-b", name: "Бета" },
        ],
      },
      "/products",
      false,
    );
    expect(await screen.findByRole("checkbox", { name: "Выбрать «Товар 1»" })).toBeInTheDocument();
    for (const name of ["Товар 1", "Товар 2", "Товар 3"]) {
      await userEvent.click(screen.getByRole("checkbox", { name: `Выбрать «${name}»` }));
    }
    await userEvent.click(screen.getByRole("button", { name: "В группу (3)" }));
    const dialog = await screen.findByRole("dialog", { name: "В группу" });
    await userEvent.click(within(dialog).getByRole("checkbox", { name: "Выбрать «Альфа»" }));
    await userEvent.click(within(dialog).getByRole("checkbox", { name: "Выбрать «Бета»" }));
    await userEvent.click(within(dialog).getByRole("button", { name: "Готово" }));

    expect(await screen.findByText("Добавлено в группы: Альфа, Бета")).toBeInTheDocument();
    expect(await screen.findByText("Все товары разложены по группам")).toBeInTheDocument();
    const link = api.requests.find((request) => request.path.endsWith("/product-groups/links"));
    expect(link).toMatchObject({
      method: "POST",
      body: {
        parent_ids: ["g-a", "g-b"],
        product_ids: ["p1", "p2", "p3"],
        group_ids: [],
      },
    });
    expect(window.localStorage.getItem(RECENT_PRODUCT_GROUPS_KEY)).toContain("Альфа");
  });

  it("внутри группы убирает выбранные элементы одним запросом", async () => {
    const { api } = renderProducts(
      {
        groups: [{ id: "g-food", name: "Продукты" }],
        products: [
          { id: "p1", name: "Молоко", purchase_count: 0 },
          { id: "p2", name: "Сыр", purchase_count: 0 },
        ],
        productLinks: [
          ["g-food", "p1"],
          ["g-food", "p2"],
        ],
      },
      "/products?tab=groups&path=g-food",
      false,
    );
    await userEvent.click(await screen.findByRole("checkbox", { name: "Выбрать «Молоко»" }));
    await userEvent.click(screen.getByRole("checkbox", { name: "Выбрать «Сыр»" }));
    await userEvent.click(screen.getByRole("button", { name: "Убрать из группы" }));
    await waitFor(() =>
      expect(api.requests.some((request) => request.path.endsWith("/links/delete"))).toBe(true),
    );
    expect(api.requests.find((request) => request.path.endsWith("/links/delete"))?.body).toEqual({
      parent_id: "g-food",
      product_ids: ["p1", "p2"],
      group_ids: [],
    });
    expect(await screen.findByText("В группе пока ничего нет")).toBeInTheDocument();
  });

  it("убирает товар из группы одним запросом и сообщает о 404", async () => {
    const { api } = renderProducts(
      {
        groups: [{ id: "g-food", name: "Продукты" }],
        products: [milk],
        productLinks: [["g-food", "p-milk"]],
        deleteError: { status: 404, detail: "Товар не найден" },
      },
      "/products?tab=groups&path=g-food",
    );

    await userEvent.click(await screen.findByRole("button", { name: "Действия: Молоко 3,2%" }));
    await userEvent.click(await screen.findByRole("menuitem", { name: "Убрать из группы" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Товар не найден");
    expect(screen.getByText("Молоко 3,2%")).toBeInTheDocument();
    expect(api.requests.some((request) => request.path.endsWith("/links/delete"))).toBe(true);
  });

  it("показывает сообщение сервера при цикле и не меняет список", async () => {
    const { api } = renderProducts(
      {
        products: [{ id: "p1", name: "Товар 1", purchase_count: 0 }],
        groups: [{ id: "g-a", name: "Альфа" }],
        linksError: { status: 409, detail: "Нельзя добавить группу «Альфа» саму в себя" },
      },
      "/products",
      false,
    );
    await userEvent.click(await screen.findByRole("checkbox", { name: "Выбрать «Товар 1»" }));
    await userEvent.click(screen.getByRole("button", { name: "В группу (1)" }));
    const dialog = await screen.findByRole("dialog", { name: "В группу" });
    await userEvent.click(within(dialog).getByRole("checkbox", { name: "Выбрать «Альфа»" }));
    await userEvent.click(within(dialog).getByRole("button", { name: "Готово" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Нельзя добавить группу «Альфа» саму в себя",
    );
    expect(screen.getByText("Товар 1")).toBeInTheDocument();
    expect(api.requests.filter((request) => request.path.endsWith("/links"))).toHaveLength(1);
  });

  it("просит подтвердить удаление и называет число элементов", async () => {
    const { api } = renderProducts(
      {
        groups: [
          { id: "g-food", name: "Продукты" },
          { id: "g-dairy", name: "Молочное" },
          { id: "g-extra", name: "Сыр" },
        ],
        products: [
          { id: "p1", name: "Молоко", purchase_count: 0 },
          { id: "p2", name: "Кефир", purchase_count: 0 },
          { id: "p3", name: "Творог", purchase_count: 0 },
        ],
        groupLinks: [
          ["g-food", "g-dairy"],
          ["g-food", "g-extra"],
        ],
        productLinks: [
          ["g-food", "p1"],
          ["g-food", "p2"],
          ["g-food", "p3"],
        ],
      },
      "/products?tab=groups&path=g-food",
    );

    await userEvent.click(await screen.findByRole("button", { name: "Действия с группой" }));
    await userEvent.click(await screen.findByRole("menuitem", { name: "Удалить" }));
    expect(await screen.findByText(/В группе 5 элементов/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Удалить" }));
    expect(await screen.findByText("Группа удалена")).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.queryByRole("heading", { level: 4, name: "Продукты" })).not.toBeInTheDocument(),
    );
    expect(
      api.requests.some(
        (request) => request.method === "DELETE" && request.path.endsWith("/g-food"),
      ),
    ).toBe(true);
  });

  it("на телефоне долгое нажатие включает выбор", async () => {
    renderProducts({ products: [{ id: "p1", name: "Товар 1", purchase_count: 0 }] });
    const title = await screen.findByRole("button", { name: "Товар 1" });
    fireEvent.pointerDown(title, {
      button: 0,
      isPrimary: true,
      clientX: 12,
      clientY: 12,
      pointerId: 1,
    });
    await new Promise((resolve) => setTimeout(resolve, 600));
    expect(await screen.findByRole("button", { name: "Отмена" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "В группу (1)" })).toBeInTheDocument();
  });
});
