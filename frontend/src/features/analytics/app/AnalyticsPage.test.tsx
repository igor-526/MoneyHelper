import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import dayjs from "dayjs";
import type { ReactNode } from "react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { WorkspaceContext } from "@/features/workspaces/hooks/WorkspaceContext";
import { ApiError, ApiClientProvider } from "@/api";
import { createQueryClient } from "@/app/createQueryClient";
import { ToastProvider } from "@/app/ToastProvider";
import { type FakeHandler, FakeApiClient } from "@/test/FakeApiClient";
import { createToastSpy } from "@/test/toastSpy";
import { createCatalog } from "@/features/products/app/catalogFixture";
import { DESKTOP_QUERY } from "@/hooks/useIsMobile";
import { setMedia } from "@/test/matchMedia";
import { AnalyticsPage } from "./AnalyticsPage";

const TEST_WORKSPACE_ID = "workspace-1";

const WALLETS = [
  {
    id: "w1",
    name: "Наличные",
    workspace_count: 1,
    auto_topup_category_id: null,
    icon: "wallet",
    currency_id: "cur1",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: null,
  },
  {
    id: "w2",
    name: "Карта",
    workspace_count: 1,
    auto_topup_category_id: null,
    icon: "credit-card",
    currency_id: "cur1",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: null,
  },
  {
    id: "w3",
    name: "Alipay",
    workspace_count: 1,
    auto_topup_category_id: null,
    icon: "wallet",
    currency_id: "cur3",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: null,
  },
];

const WORKSPACES = [
  {
    id: TEST_WORKSPACE_ID,
    name: "Дом",
    currency_id: "cur2",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: null,
  },
];

const CATEGORIES = [
  {
    id: "c1",
    type: "income",
    name: "Зарплата",
    parent_id: null,
    icon: "banknote",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: null,
  },
  {
    id: "c1_bonus",
    type: "income",
    name: "Премия",
    parent_id: "c1",
    icon: "banknote",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: null,
  },
  {
    id: "c2",
    type: "expense",
    name: "Продукты",
    parent_id: null,
    icon: "coins",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: null,
  },
  {
    id: "c3",
    type: "expense",
    name: "Кафе",
    parent_id: null,
    icon: "coins",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: null,
  },
  {
    id: "c4",
    type: "expense",
    name: "Овощи",
    parent_id: "c2",
    icon: "coins",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: null,
  },
  {
    id: "c5",
    type: "expense",
    name: "Томаты",
    parent_id: "c4",
    icon: "coins",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: null,
  },
];

const CURRENCIES = [
  { id: "cur1", code: "USD", name: "Доллар США", decimal_places: 2 },
  { id: "cur2", code: "RUB", name: "Российский рубль", decimal_places: 2 },
  { id: "cur3", code: "CNY", name: "Китайский юань", decimal_places: 2 },
  { id: "cur4", code: "USDT", name: "Tether", decimal_places: 2 },
];

function referencePage(items: unknown[]) {
  return { items, total: items.length, limit: 100, offset: 0 };
}

function withFixtures(handler: FakeHandler, categories = CATEGORIES): FakeHandler {
  return (request) => {
    if (request.path === `/api/workspaces/${TEST_WORKSPACE_ID}/wallets`)
      return referencePage(WALLETS);
    if (request.path === `/api/workspaces/${TEST_WORKSPACE_ID}/categories`)
      return referencePage(
        categories.filter(
          (category) => !request.query?.type || category.type === request.query.type,
        ),
      );
    if (request.path === "/api/workspaces") return referencePage(WORKSPACES);
    if (request.path === "/api/currencies") return referencePage(CURRENCIES);
    if (request.path === `/api/workspaces/${TEST_WORKSPACE_ID}/tags`) {
      if (request.query?.type === "expense") return { items: ["поездка", "обед"] };
      if (request.query?.type === "income") return { items: ["обмен", "бонус"] };
      return { items: ["бонус", "обед", "обмен", "поездка"] };
    }
    return handler(request);
  };
}

function analyticsResult(
  buckets: { group_key: string; income: string; expense: string }[],
  unconvertedCurrencies: string[] = [],
) {
  return {
    display_currency_id: "cur2",
    buckets,
    unconverted_currencies: unconvertedCurrencies,
  };
}

function LocationProbe() {
  const location = useLocation();
  return <output data-testid="location">{`${location.pathname}${location.search}`}</output>;
}

function setup(handler: FakeHandler, categories = CATEGORIES) {
  const api = new FakeApiClient(withFixtures(handler, categories));
  const toast = createToastSpy();
  const client = createQueryClient(toast);
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>
      <ApiClientProvider client={api}>
        <WorkspaceContext.Provider value={TEST_WORKSPACE_ID}>
          <ToastProvider>
            <MemoryRouter initialEntries={["/analytics"]}>
              <LocationProbe />
              <Routes>
                <Route path="/analytics" element={children} />
                <Route path="/transactions" element={<p>Страница операций</p>} />
              </Routes>
            </MemoryRouter>
          </ToastProvider>
        </WorkspaceContext.Provider>
      </ApiClientProvider>
    </QueryClientProvider>
  );
  return { api, toast, wrapper };
}

function analyticsRequests(api: FakeApiClient) {
  return api.requests.filter((r) => r.path === `/api/workspaces/${TEST_WORKSPACE_ID}/analytics`);
}

function positionRequests(api: FakeApiClient) {
  return api.requests.filter(
    (r) => r.path === `/api/workspaces/${TEST_WORKSPACE_ID}/analytics/positions`,
  );
}

function positionSumResult(
  buckets: { group_key: string; income: string; expense: string }[],
  missingIds: string[] = [],
) {
  return {
    display_currency_id: "cur2",
    buckets,
    unconverted_currencies: [],
    missing_ids: missingIds,
    mode: "sum",
  };
}

function positionPriceResult(overrides: Record<string, unknown> = {}) {
  return {
    display_currency_id: "cur2",
    unconverted_currencies: [],
    missing_ids: [],
    mode: "price",
    unit_kind: "кг",
    unit_label: "RUB/кг",
    available_unit_kinds: [
      { unit_kind: "кг", unit_label: "RUB/кг", position_count: 2 },
      { unit_kind: "шт", unit_label: "RUB/шт", position_count: 1 },
    ],
    points: [
      {
        date: "2026-01-01",
        price: "80.00",
        amount: "80.00",
        quantity: "1.0000000001",
        position_count: 1,
      },
      {
        date: "2026-01-03",
        price: "90.00",
        amount: "90.00",
        quantity: "1",
        position_count: 1,
      },
    ],
    totals: {
      min_price: "80.00",
      min_date: "2026-01-01",
      max_price: "90.00",
      max_date: "2026-01-03",
      avg_price: "85.00",
      last_price: "90.00",
      change_percent: "12.50",
    },
    unpriced_without_unit: 1,
    unpriced_other_unit: 1,
    ...overrides,
  };
}

const BUCKETS = [
  { group_key: "c2", income: "0", expense: "300.00" },
  { group_key: "c3", income: "0", expense: "700.00" },
];

const INCOME_BUCKETS = [
  { group_key: "c1", income: "1000.00", expense: "0" },
  { group_key: "c1_bonus", income: "250.00", expense: "0" },
];

function categoryNames() {
  return screen
    .getAllByRole("listitem")
    .map((item) => item.textContent ?? "")
    .map((text) => text.replace(/\d.*$/, "").trim());
}

async function openSelectDropdown(combobox: HTMLElement) {
  if (combobox.getAttribute("aria-expanded") !== "true") {
    await userEvent.click(combobox);
  }
  return waitFor(() => {
    const nodes = document.querySelectorAll(
      ".ant-select-dropdown:not(.ant-select-dropdown-hidden)",
    );
    if (nodes.length === 0) throw new Error("Выпадающий список ещё не отрисован");
    return nodes[nodes.length - 1] as HTMLElement;
  });
}

async function selectOnlyInFilters(comboboxName: string, optionLabels: string[]) {
  await userEvent.click(screen.getByRole("button", { name: "Фильтры" }));
  const dialog = await screen.findByRole("dialog");
  const combobox = within(dialog).getByRole("combobox", { name: comboboxName });
  const dropdown = await openSelectDropdown(combobox);
  const selectedOptions = [
    ...dropdown.querySelectorAll<HTMLElement>(
      ".ant-select-item-option-selected .ant-select-item-option-content",
    ),
  ];
  for (const option of selectedOptions) {
    await userEvent.click(option);
  }
  for (const label of optionLabels) {
    await userEvent.click(within(dropdown).getByText(label));
  }
  await userEvent.click(within(dialog).getByRole("button", { name: "Применить" }));
  await waitFor(() => expect(dialog).not.toBeVisible());
}

describe("AnalyticsPage", () => {
  it.each([
    {
      direction: "Расход",
      mode: "Категории",
      category: "Продукты",
      tag: "поездка",
      type: "expense",
      groupBy: "category",
    },
    {
      direction: "Расход",
      mode: "Трата",
      category: "Продукты",
      tag: "поездка",
      type: "expense",
      groupBy: "day",
    },
    {
      direction: "Доход",
      mode: "Категории",
      category: "Зарплата",
      tag: "обмен",
      type: "income",
      groupBy: "category",
    },
    {
      direction: "Доход",
      mode: "Пополнения",
      category: "Зарплата",
      tag: "обмен",
      type: "income",
      groupBy: "day",
    },
  ])(
    "очищает запрос и Badge после снятия выбора: $direction / $mode",
    async ({ direction, mode, category, tag, type, groupBy }) => {
      const { api, wrapper } = setup(() => analyticsResult([]));
      render(<AnalyticsPage />, { wrapper });
      await userEvent.click(
        within(screen.getByRole("radiogroup", { name: "Направление" })).getByText(direction),
      );
      await userEvent.click(
        within(screen.getByRole("radiogroup", { name: "Режим" })).getByText(mode),
      );
      await waitFor(() =>
        expect(analyticsRequests(api).at(-1)?.query).toMatchObject({ type, group_by: groupBy }),
      );
      const initialQuery = analyticsRequests(api).at(-1)?.query;
      expect(initialQuery?.wallet_ids).toBeUndefined();
      expect(initialQuery?.category_ids).toBeUndefined();
      expect(initialQuery).not.toHaveProperty("tags");
      expect(initialQuery).not.toHaveProperty("untagged");
      await selectOnlyInFilters("Кошелёк", ["Наличные"]);
      await selectOnlyInFilters("Категория", [category]);
      await selectOnlyInFilters("Теги", [tag, "Без тега"]);
      const badge = screen
        .getByRole("button", { name: "Фильтры" })
        .closest(".ant-badge") as HTMLElement;
      expect(within(badge).getByText("3")).toBeInTheDocument();
      const before = analyticsRequests(api).length;
      await userEvent.click(screen.getByRole("button", { name: "Фильтры" }));
      const dialog = await screen.findByRole("dialog");
      for (const [label, option] of [
        ["Кошелёк", "Наличные"],
        ["Категория", category],
        ["Теги", tag],
        ["Теги", "Без тега"],
      ] as const) {
        const dropdown = await openSelectDropdown(
          within(dialog).getByRole("combobox", { name: label }),
        );
        await userEvent.click(await within(dropdown).findByText(option));
      }
      expect(analyticsRequests(api)).toHaveLength(before);
      expect(within(badge).getByText("3")).toBeInTheDocument();
      await userEvent.click(within(dialog).getByRole("button", { name: "Применить" }));
      await waitFor(() => expect(dialog).not.toBeVisible());
      await waitFor(() => {
        const query = analyticsRequests(api).at(-1)?.query;
        expect(query).toMatchObject({ type, group_by: groupBy });
        expect(query?.wallet_ids).toBeUndefined();
        expect(query?.category_ids).toBeUndefined();
        expect(query).not.toHaveProperty("tags");
        expect(query).not.toHaveProperty("untagged");
      });
      expect(badge.querySelector('.ant-badge-count[data-show="true"]')).not.toBeInTheDocument();
    },
  );

  it("отображает верхние вкладки «Расход» / «Доход» и нижние вкладки режимов", async () => {
    const { api, wrapper } = setup((request) =>
      analyticsResult(request.query?.type === "income" ? INCOME_BUCKETS : BUCKETS),
    );
    render(<AnalyticsPage />, { wrapper });
    await screen.findByText("По всем категориям");

    const directionTabs = screen.getByRole("radiogroup", { name: "Направление" });
    expect(within(directionTabs).getByRole("radio", { name: "Расход" })).toBeChecked();
    expect(within(directionTabs).getByRole("radio", { name: "Доход" })).not.toBeChecked();

    const modeTabs = screen.getByRole("radiogroup", { name: "Режим" });
    expect(within(modeTabs).getAllByRole("radio")).toHaveLength(2);
    expect(within(modeTabs).getByRole("radio", { name: "Категории" })).toBeChecked();
    expect(within(modeTabs).getByRole("radio", { name: "Трата" })).not.toBeChecked();
    expect(screen.queryByRole("radio", { name: "Курс" })).not.toBeInTheDocument();

    await userEvent.click(within(directionTabs).getByText("Доход"));
    expect(within(directionTabs).getByRole("radio", { name: "Доход" })).toBeChecked();
    expect(within(modeTabs).getByRole("radio", { name: "Категории" })).toBeChecked();
    expect(within(modeTabs).getByRole("radio", { name: "Пополнения" })).toBeInTheDocument();
    await waitFor(() =>
      expect(analyticsRequests(api).at(-1)?.query).toMatchObject({
        group_by: "category",
        type: "income",
      }),
    );
    const incomeList = await screen.findByRole("list", { name: "Пополнения по категориям" });
    expect(incomeList).toBeInTheDocument();
    expect(within(incomeList).getAllByText("1250.00 RUB")).toHaveLength(2);
    expect(
      within(incomeList).getByRole("button", { name: /^Зарплата\s+1250\.00 RUB/ }),
    ).toBeInTheDocument();
  });

  it("изолирует фильтры между направлениями «Расход» и «Доход»", async () => {
    const { api, wrapper } = setup((request) =>
      analyticsResult(request.query?.type === "income" ? INCOME_BUCKETS : BUCKETS),
    );
    render(<AnalyticsPage />, { wrapper });
    await screen.findByText("По всем категориям");

    await selectOnlyInFilters("Кошелёк", ["Карта"]);
    await selectOnlyInFilters("Категория", ["Кафе"]);
    await waitFor(() =>
      expect(analyticsRequests(api).at(-1)?.query).toMatchObject({
        type: "expense",
        wallet_ids: "w2",
        category_ids: "c3",
      }),
    );

    const directionTabs = screen.getByRole("radiogroup", { name: "Направление" });
    await userEvent.click(within(directionTabs).getByText("Доход"));
    await waitFor(() => {
      const query = analyticsRequests(api).at(-1)?.query;
      expect(query?.type).toBe("income");
      expect(query?.wallet_ids).toBeUndefined();
      expect(query?.category_ids).toBeUndefined();
    });

    await userEvent.click(screen.getByRole("button", { name: "Фильтры" }));
    const dialog = await screen.findByRole("dialog");
    const dropdown = await openSelectDropdown(
      within(dialog).getByRole("combobox", { name: "Категория" }),
    );
    expect(within(dropdown).getByText("Зарплата")).toBeInTheDocument();
    expect(within(dropdown).queryByText("Кафе")).not.toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("button", { name: "Сбросить" }));
    await waitFor(() => expect(dialog).not.toBeVisible());

    await userEvent.click(within(directionTabs).getByText("Расход"));
    await waitFor(() =>
      expect(analyticsRequests(api).at(-1)?.query).toMatchObject({
        type: "expense",
        wallet_ids: "w2",
        category_ids: "c3",
      }),
    );
  });

  it("переключатель включает исключённые операции во всех режимах", async () => {
    const { api, wrapper } = setup((request) =>
      analyticsResult(request.query?.group_by === "day" ? [] : BUCKETS),
    );
    render(<AnalyticsPage />, { wrapper });
    await screen.findByText("По всем категориям");
    const toggle = screen.getByRole("checkbox", {
      name: "Включать операции «Не участвует в аналитике»",
    });
    expect(toggle).not.toBeChecked();
    await userEvent.click(toggle);
    await waitFor(() => expect(analyticsRequests(api).at(-1)?.query?.include_excluded).toBe(true));
    await userEvent.click(
      within(screen.getByRole("radiogroup", { name: "Режим" })).getByText("Трата"),
    );
    await waitFor(() =>
      expect(analyticsRequests(api).at(-1)?.query).toMatchObject({
        group_by: "day",
        include_excluded: true,
      }),
    );
  });

  it("по умолчанию: режим «Категории», весь период, запрос расходов по категориям без дат и фильтров", async () => {
    const { api, wrapper } = setup(() => analyticsResult(BUCKETS));
    render(<AnalyticsPage />, { wrapper });

    expect(await screen.findByText("По всем категориям")).toBeInTheDocument();
    expect(screen.getByText("Весь период")).toBeInTheDocument();
    expect(screen.getByText("Категории")).toBeInTheDocument();
    const query = analyticsRequests(api)[0]?.query;
    expect(query).toMatchObject({ group_by: "category", type: "expense" });
    expect(query?.date_from).toBeUndefined();
    expect(query?.date_to).toBeUndefined();
    expect(query?.wallet_ids).toBeUndefined();
    expect(query?.category_ids).toBeUndefined();
    expect(query?.display_currency).toBeUndefined();
  });

  it("список: итог «По всем категориям» первой строкой, затем категории по убыванию суммы в валюте воркспейса", async () => {
    const { wrapper } = setup(() => analyticsResult(BUCKETS));
    render(<AnalyticsPage />, { wrapper });

    await screen.findByText("По всем категориям");

    expect(categoryNames()).toEqual(["По всем категориям", "Кафе", "Продукты"]);
    expect(screen.getByText("1000.00 RUB")).toBeInTheDocument();
    expect(screen.getByText("700.00 RUB")).toBeInTheDocument();
    expect(screen.getByText("70.0%")).toBeInTheDocument();
  });

  it("компактная панель: кнопка сортировки меняет порядок и отключается в «Диаграмма»", async () => {
    const { wrapper } = setup(() => analyticsResult(BUCKETS));
    render(<AnalyticsPage />, { wrapper });
    await screen.findByText("По всем категориям");

    const sortButton = screen.getByRole("button", { name: "Сначала большие" });
    expect(sortButton).toBeEnabled();
    await userEvent.click(sortButton);

    expect(categoryNames()).toEqual(["По всем категориям", "Продукты", "Кафе"]);
    const ascButton = screen.getByRole("button", { name: "Сначала меньшие" });
    expect(ascButton).toBeEnabled();

    await userEvent.click(screen.getByText("Диаграмма"));
    expect(screen.getByRole("button", { name: "Сначала меньшие" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Фильтры" })).toBeEnabled();
  });

  it("представление «Диаграмма» показывает легенду с суммами и долями", async () => {
    const { wrapper } = setup(() => analyticsResult(BUCKETS));
    render(<AnalyticsPage />, { wrapper });
    await screen.findByText("По всем категориям");

    await userEvent.click(screen.getByText("Диаграмма"));

    expect(
      screen.getByRole("img", { name: /Круговая диаграмма расходов по категориям/ }),
    ).toBeInTheDocument();
    expect(screen.getByText("700.00 RUB · 70.0%")).toBeInTheDocument();
    expect(screen.queryByText("По всем категориям")).not.toBeInTheDocument();
  });

  it("сортирует только корни по итогам деревьев и строит диаграмму без потомков", async () => {
    const { wrapper } = setup(() =>
      analyticsResult([
        ...BUCKETS,
        { group_key: "c5", income: "0", expense: "250.00" },
        { group_key: "c4", income: "0", expense: "450.00" },
      ]),
    );
    render(<AnalyticsPage />, { wrapper });
    await screen.findByText("По всем категориям");

    const products = ["Продукты", "Продукты / Овощи", "Продукты / Овощи / Томаты"];
    expect(categoryNames()).toEqual(["По всем категориям", ...products, "Кафе"]);
    expect(screen.getByText("1700.00 RUB")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Сначала большие" }));
    expect(categoryNames()).toEqual(["По всем категориям", "Кафе", ...products]);

    await userEvent.click(screen.getByText("Диаграмма"));
    const legend = within(screen.getByRole("list", { name: "Легенда диаграммы" }));
    expect(legend.getAllByRole("listitem")).toHaveLength(2);
    expect(legend.getByText("1000.00 RUB · 58.8%")).toBeInTheDocument();
    expect(legend.getByText("700.00 RUB · 41.2%")).toBeInTheDocument();
    expect(legend.queryByText(/Овощи|Томаты/)).not.toBeInTheDocument();
  });

  it("кнопка «Месяц» запрашивает аналитику за текущий календарный месяц", async () => {
    const { api, wrapper } = setup(() => analyticsResult(BUCKETS));
    render(<AnalyticsPage />, { wrapper });
    await screen.findByText("По всем категориям");

    await userEvent.click(screen.getByRole("button", { name: "Месяц" }));

    await waitFor(() => expect(analyticsRequests(api).at(-1)?.query).toHaveProperty("date_from"));
    const query = analyticsRequests(api).at(-1)?.query as Record<string, string>;
    expect(query.date_from).toBe(dayjs().startOf("month").format("YYYY-MM-DDTHH:mm:ss"));
    expect(query.date_to).toBe(dayjs().endOf("month").format("YYYY-MM-DDTHH:mm:ss"));
    expect(screen.getByText("Выбранный период")).toBeInTheDocument();
  });

  it("пустой результат в «Категории» показывает пустое состояние и оставляет панель с кнопкой «Фильтры»", async () => {
    const { api, wrapper } = setup(() => analyticsResult([]));
    render(<AnalyticsPage />, { wrapper });

    expect(await screen.findByText("Нет расходов за выбранный период")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Фильтры" })).toBeInTheDocument();

    await selectOnlyInFilters("Кошелёк", ["Наличные"]);
    await selectOnlyInFilters("Кошелёк", []);
    await waitFor(() => expect(analyticsRequests(api).at(-1)?.query?.wallet_ids).toBeUndefined());

    await userEvent.click(
      within(screen.getByRole("radiogroup", { name: "Направление" })).getByText("Доход"),
    );
    expect(await screen.findByText("Нет пополнений за выбранный период")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Фильтры" })).toBeInTheDocument();
  });

  it("валюты без курса показываются предупреждением", async () => {
    const { wrapper } = setup(() => analyticsResult(BUCKETS, ["cur3"]));
    render(<AnalyticsPage />, { wrapper });

    expect(await screen.findByText(/Операции в валютах CNY не вошли в итоги/)).toBeInTheDocument();
  });

  it("ошибка загрузки показывает toast (общий обработчик)", async () => {
    const { toast, wrapper } = setup((request) => {
      if (request.path.endsWith("/analytics")) {
        throw new ApiError({ kind: "not_found", status: 404, detail: "Не найдено" });
      }
      return undefined;
    });
    render(<AnalyticsPage />, { wrapper });

    await waitFor(() => expect(toast.error).toHaveBeenCalled());
  });

  describe("быстрый переход из «Категории» в «Операции»", () => {
    it("клик на «По всем категориям» не выполняет переход", async () => {
      const { wrapper } = setup(() => analyticsResult(BUCKETS));
      render(<AnalyticsPage />, { wrapper });
      await screen.findByText("По всем категориям");

      await userEvent.click(screen.getByText("По всем категориям"));
      expect(screen.getByTestId("location")).toHaveTextContent("/analytics");
    });

    it("клик на дочернюю категорию переходит в /transactions с периодом и кошельками без includeExcluded", async () => {
      const { wrapper } = setup(() =>
        analyticsResult([
          ...BUCKETS,
          { group_key: "c4", income: "0", expense: "100.00" },
          { group_key: "c5", income: "0", expense: "50.00" },
        ]),
      );
      render(<AnalyticsPage />, { wrapper });
      await screen.findByText("По всем категориям");

      await userEvent.click(screen.getByRole("button", { name: "Месяц" }));
      await userEvent.click(
        screen.getByRole("checkbox", { name: "Включать операции «Не участвует в аналитике»" }),
      );
      await selectOnlyInFilters("Кошелёк", ["Наличные", "Карта"]);

      await userEvent.click(screen.getByRole("button", { name: /Томаты/ }));

      expect(await screen.findByText("Страница операций")).toBeInTheDocument();
      const target = new URL(screen.getByTestId("location").textContent ?? "", "http://test");
      expect(target.pathname).toBe("/transactions");
      expect(target.searchParams.get("tab")).toBe("expense");
      expect(target.searchParams.get("category_ids")).toBe("c5");
      expect(target.searchParams.get("wallet_ids")).toBe("w1,w2");
      expect(target.searchParams.get("date_from")).toBe(
        dayjs().startOf("month").format("YYYY-MM-DD"),
      );
      expect(target.searchParams.get("date_to")).toBe(dayjs().endOf("month").format("YYYY-MM-DD"));
      expect(target.searchParams.has("include_excluded")).toBe(false);
    });

    it("клик на корневую категорию пересекает ветвь с активным фильтром категорий", async () => {
      const { wrapper } = setup(() =>
        analyticsResult([
          { group_key: "c2", income: "0", expense: "300.00" },
          { group_key: "c4", income: "0", expense: "100.00" },
          { group_key: "c5", income: "0", expense: "50.00" },
        ]),
      );
      render(<AnalyticsPage />, { wrapper });
      await screen.findByText("По всем категориям");

      await selectOnlyInFilters("Категория", ["Продукты", "Продукты / Овощи"]);
      await userEvent.click(screen.getByRole("button", { name: /^Продукты\s+450\.00 RUB/ }));

      expect(await screen.findByText("Страница операций")).toBeInTheDocument();
      const target = new URL(screen.getByTestId("location").textContent ?? "", "http://test");
      expect(target.searchParams.get("tab")).toBe("expense");
      expect(target.searchParams.get("category_ids")).toBe("c2,c4");
    });

    it("в «Диаграмма» клик по кругу ничего не делает, а клик по «Прочие» в легенде доходов переходит в topup", async () => {
      const manyIncomeCategories = [
        ...Array.from({ length: 9 }, (_, i) => ({
          id: `i${i + 1}`,
          type: "income" as const,
          name: `Доход ${i + 1}`,
          parent_id: null,
          icon: "banknote",
          created_at: "2026-01-01T00:00:00Z",
          updated_at: null,
        })),
        {
          id: "i8_child",
          type: "income" as const,
          name: "Поддоход 8",
          parent_id: "i8",
          icon: "banknote",
          created_at: "2026-01-01T00:00:00Z",
          updated_at: null,
        },
      ];
      const manyIncomeBuckets = [
        ...Array.from({ length: 7 }, (_, i) => ({
          group_key: `i${i + 1}`,
          income: String((10 - i) * 100),
          expense: "0",
        })),
        { group_key: "i8", income: "20", expense: "0" },
        { group_key: "i8_child", income: "10", expense: "0" },
        { group_key: "i9", income: "15", expense: "0" },
      ];
      const { wrapper } = setup(() => analyticsResult(manyIncomeBuckets), manyIncomeCategories);
      render(<AnalyticsPage />, { wrapper });
      await screen.findByText("Нет расходов за выбранный период");

      await userEvent.click(
        within(screen.getByRole("radiogroup", { name: "Направление" })).getByText("Доход"),
      );
      await screen.findByText("По всем категориям");
      await userEvent.click(screen.getByText("Диаграмма"));

      const chart = screen.getByRole("img", {
        name: "Круговая диаграмма пополнений по категориям",
      });
      await userEvent.click(chart);
      expect(screen.getByTestId("location")).toHaveTextContent("/analytics");

      const legend = screen.getByRole("list", { name: "Легенда диаграммы" });
      await userEvent.click(within(legend).getByRole("button", { name: /Прочие/ }));

      expect(await screen.findByText("Страница операций")).toBeInTheDocument();
      const target = new URL(screen.getByTestId("location").textContent ?? "", "http://test");
      expect(target.pathname).toBe("/transactions");
      expect(target.searchParams.get("tab")).toBe("topup");
      expect(target.searchParams.get("category_ids")).toBe("i8,i8_child,i9");
    });
  });

  describe("режимы «Трата» и «Пополнения»", () => {
    const DAY_BUCKETS = [
      { group_key: "2026-01-01", income: "0", expense: "100.00" },
      { group_key: "2026-01-03", income: "0", expense: "50.00" },
    ];
    const INCOME_DAY_BUCKETS = [
      { group_key: "2026-01-01", income: "500.00", expense: "0" },
      { group_key: "2026-01-03", income: "250.00", expense: "0" },
    ];

    async function openSpending(api: ReturnType<typeof setup>) {
      render(<AnalyticsPage />, { wrapper: api.wrapper });
      await userEvent.click(screen.getByText("Трата"));
      await screen.findByRole("img", { name: /График трат по дням/ });
    }

    it("запрашивает локальные расходы по дням без timezone и показывает итог, график и статистику", async () => {
      const api = setup(() => analyticsResult(DAY_BUCKETS));
      await openSpending(api);

      const query = analyticsRequests(api.api).at(-1)?.query;
      expect(query).toMatchObject({
        group_by: "day",
        type: "expense",
      });
      expect(query?.timezone).toBeUndefined();
      expect(query?.wallet_ids).toBeUndefined();
      expect(query?.category_ids).toBeUndefined();
      expect(screen.getByText("Всего: 150.00 RUB")).toBeInTheDocument();
      expect(screen.getByRole("table", { name: "Статистика дневных трат" })).toBeInTheDocument();
    });

    it("без трат показывает пустое состояние", async () => {
      const api = setup(() => analyticsResult([]));
      render(<AnalyticsPage />, { wrapper: api.wrapper });
      await userEvent.click(screen.getByText("Трата"));

      expect(await screen.findByText("Нет расходов за выбранный период")).toBeInTheDocument();
    });

    it("мультивыбор в «Трата»: «Применить» отправляет wallet_ids и category_ids, «Сбросить» снимает", async () => {
      const api = setup(() => analyticsResult(DAY_BUCKETS));
      await openSpending(api);

      await selectOnlyInFilters("Кошелёк", ["Наличные", "Карта"]);
      await selectOnlyInFilters("Категория", ["Кафе", "Продукты / Овощи"]);
      await waitFor(() =>
        expect(analyticsRequests(api.api).at(-1)?.query).toMatchObject({
          wallet_ids: "w1,w2",
          category_ids: "c3,c4",
        }),
      );

      await userEvent.click(screen.getByRole("button", { name: "Фильтры" }));
      const dialog = await screen.findByRole("dialog");
      await userEvent.click(within(dialog).getByRole("button", { name: "Сбросить" }));

      await waitFor(() => {
        const query = analyticsRequests(api.api).at(-1)?.query;
        expect(query?.wallet_ids).toBeUndefined();
        expect(query?.category_ids).toBeUndefined();
      });
    });

    it("в окне фильтров есть команды «Выбрать всё» и «Инвертировать выбор», и только категории нужного типа", async () => {
      const api = setup(() => analyticsResult(DAY_BUCKETS));
      await openSpending(api);

      await userEvent.click(screen.getByRole("button", { name: "Фильтры" }));
      const dialog = await screen.findByRole("dialog");
      const dropdown = await openSelectDropdown(
        within(dialog).getByRole("combobox", { name: "Категория" }),
      );

      expect(within(dropdown).getByText("Выбрать всё")).toBeInTheDocument();
      expect(within(dropdown).getByText("Инвертировать выбор")).toBeInTheDocument();
      expect(within(dropdown).getByText("Продукты")).toBeInTheDocument();
      expect(within(dropdown).queryByText("Зарплата")).not.toBeInTheDocument();
    });

    it("режим «Пополнения» в направлении «Доход» запрашивает type=income и показывает график и статистику", async () => {
      const api = setup((request) =>
        analyticsResult(request.query?.type === "income" ? INCOME_DAY_BUCKETS : []),
      );
      render(<AnalyticsPage />, { wrapper: api.wrapper });
      await userEvent.click(
        within(screen.getByRole("radiogroup", { name: "Направление" })).getByText("Доход"),
      );
      await userEvent.click(
        within(screen.getByRole("radiogroup", { name: "Режим" })).getByText("Пополнения"),
      );

      expect(
        await screen.findByRole("img", { name: "График пополнений по дням, RUB" }),
      ).toBeInTheDocument();
      expect(analyticsRequests(api.api).at(-1)?.query).toMatchObject({
        group_by: "day",
        type: "income",
      });
      expect(screen.getByText("Всего: 750.00 RUB")).toBeInTheDocument();
      expect(
        screen.getByRole("table", { name: "Статистика дневных пополнений" }),
      ).toBeInTheDocument();
    });

    it("пустой режим «Пополнения» показывает пустое состояние пополнений", async () => {
      const api = setup(() => analyticsResult([]));
      render(<AnalyticsPage />, { wrapper: api.wrapper });
      await userEvent.click(
        within(screen.getByRole("radiogroup", { name: "Направление" })).getByText("Доход"),
      );
      await userEvent.click(
        within(screen.getByRole("radiogroup", { name: "Режим" })).getByText("Пополнения"),
      );

      expect(await screen.findByText("Нет пополнений за выбранный период")).toBeInTheDocument();
    });
  });

  describe("фильтрация по тегам", () => {
    it("показывает типизированные теги + «Без тега», изолирует состояние по направлениям и режимам", async () => {
      const { api, wrapper } = setup((request) => {
        if (request.query?.group_by === "day") {
          return analyticsResult([{ group_key: "2026-01-01", income: "0", expense: "150.00" }]);
        }
        return analyticsResult(request.query?.type === "income" ? INCOME_BUCKETS : BUCKETS);
      });
      render(<AnalyticsPage />, { wrapper });
      await screen.findByText("По всем категориям");

      // В «Расход → Категории» доступны только теги расходов и «Без тега» последним
      await userEvent.click(screen.getByRole("button", { name: "Фильтры" }));
      let dialog = await screen.findByRole("dialog");
      let dropdown = await openSelectDropdown(
        within(dialog).getByRole("combobox", { name: "Теги" }),
      );
      await waitFor(() => expect(within(dropdown).getByText("поездка")).toBeInTheDocument());
      expect(
        [...dropdown.querySelectorAll<HTMLElement>(".ant-select-item-option-content")].map(
          (node) => node.textContent,
        ),
      ).toEqual(["Выбрать всё", "Инвертировать выбор", "поездка", "обед", "Без тега"]);
      expect(within(dropdown).queryByText("обмен")).not.toBeInTheDocument();

      await userEvent.click(within(dropdown).getByText("поездка"));
      await userEvent.click(within(dropdown).getByText("Без тега"));
      await userEvent.click(within(dialog).getByRole("button", { name: "Применить" }));
      await waitFor(() => expect(dialog).not.toBeVisible());

      await waitFor(() =>
        expect(analyticsRequests(api).at(-1)?.query).toMatchObject({
          group_by: "category",
          type: "expense",
          tags: "поездка",
          untagged: true,
        }),
      );

      // Переключение в «Трата» не наследует теги «Категории»
      await userEvent.click(
        within(screen.getByRole("radiogroup", { name: "Режим" })).getByText("Трата"),
      );
      await waitFor(() => {
        const last = analyticsRequests(api).at(-1)?.query;
        expect(last?.group_by).toBe("day");
        expect(last?.tags).toBeUndefined();
        expect(last?.untagged).toBeUndefined();
      });

      // Переключение в «Доход → Категории» показывает только теги пополнений
      await userEvent.click(
        within(screen.getByRole("radiogroup", { name: "Направление" })).getByText("Доход"),
      );
      await userEvent.click(
        within(screen.getByRole("radiogroup", { name: "Режим" })).getByText("Категории"),
      );
      await screen.findByText("По всем категориям");

      await userEvent.click(screen.getByRole("button", { name: "Фильтры" }));
      dialog = await screen.findByRole("dialog");
      dropdown = await openSelectDropdown(within(dialog).getByRole("combobox", { name: "Теги" }));
      await waitFor(() => expect(within(dropdown).getByText("обмен")).toBeInTheDocument());
      expect(within(dropdown).queryByText("поездка")).not.toBeInTheDocument();
    });

    it("передаёт tags и untagged при быстром переходе из «Категории» в /transactions", async () => {
      const { wrapper } = setup(() =>
        analyticsResult([
          ...BUCKETS,
          { group_key: "c4", income: "0", expense: "100.00" },
          { group_key: "c5", income: "0", expense: "50.00" },
        ]),
      );
      render(<AnalyticsPage />, { wrapper });
      await screen.findByText("По всем категориям");

      await selectOnlyInFilters("Теги", ["поездка", "Без тега"]);
      await userEvent.click(screen.getByRole("button", { name: /Томаты/ }));

      expect(await screen.findByText("Страница операций")).toBeInTheDocument();
      const target = new URL(screen.getByTestId("location").textContent ?? "", "http://test");
      expect(target.pathname).toBe("/transactions");
      expect(target.searchParams.get("tab")).toBe("expense");
      expect(target.searchParams.get("category_ids")).toBe("c5");
      expect(target.searchParams.get("tags")).toBe("поездка");
      expect(target.searchParams.get("untagged")).toBe("true");
    });

    it("в режиме «Трата» отправляет tags/untagged и сбрасывает их кнопкой «Сбросить»", async () => {
      const { api, wrapper } = setup(() =>
        analyticsResult([{ group_key: "2026-01-01", income: "0", expense: "150.00" }]),
      );
      render(<AnalyticsPage />, { wrapper });
      await userEvent.click(
        within(screen.getByRole("radiogroup", { name: "Режим" })).getByText("Трата"),
      );
      await screen.findByText("Всего: 150.00 RUB");

      await selectOnlyInFilters("Теги", ["обед"]);
      await waitFor(() =>
        expect(analyticsRequests(api).at(-1)?.query).toMatchObject({
          group_by: "day",
          type: "expense",
          tags: "обед",
        }),
      );

      await userEvent.click(screen.getByRole("button", { name: "Фильтры" }));
      const dialog = await screen.findByRole("dialog");
      await userEvent.click(within(dialog).getByRole("button", { name: "Сбросить" }));
      await waitFor(() => {
        const last = analyticsRequests(api).at(-1)?.query;
        expect(last?.tags).toBeUndefined();
        expect(last?.untagged).toBeUndefined();
      });
    });
  });

  describe("фильтр товаров в режиме «Трата»", () => {
    const DAY_BUCKETS = [{ group_key: "2026-01-01", income: "0", expense: "80.00" }];
    const CATALOG = {
      products: [{ id: "p-milk", name: "Молоко 3,2%" }],
      groups: [{ id: "g-dairy", name: "Молочное" }],
    };

    function setupProducts(positions: (request: { query?: Record<string, unknown> }) => unknown) {
      const catalog = createCatalog(TEST_WORKSPACE_ID, CATALOG);
      return setup((request) => {
        if (request.path.endsWith("/analytics/positions")) return positions(request);
        if (request.path.includes("/products") || request.path.includes("/product-groups")) {
          return catalog(request);
        }
        if (request.path.endsWith("/analytics")) {
          return analyticsResult(
            request.query?.group_by === "day"
              ? [{ group_key: "2026-01-01", income: "0", expense: "150.00" }]
              : BUCKETS,
          );
        }
        return undefined;
      });
    }

    async function openSpendingFilters() {
      await userEvent.click(screen.getByText("Трата"));
      await screen.findByText("Всего: 150.00 RUB");
      await userEvent.click(screen.getByRole("button", { name: "Фильтры" }));
      return screen.findByRole("dialog", { name: "Фильтры" });
    }

    async function findPicker() {
      const search = await screen.findByRole("textbox", { name: "Поиск товаров и групп" });
      const picker = search.closest("[role='dialog']");
      if (!(picker instanceof HTMLElement)) throw new Error("Окно выбора не найдено");
      return picker;
    }

    async function chooseMilk(dialog: HTMLElement) {
      await userEvent.click(within(dialog).getByRole("button", { name: "Товар" }));
      const picker = await findPicker();
      await userEvent.type(
        within(picker).getByRole("textbox", { name: "Поиск товаров и групп" }),
        "мол",
      );
      await userEvent.click(
        await within(picker).findByRole("checkbox", { name: "Выбрать «Молоко 3,2%»" }),
      );
      await userEvent.click(within(picker).getByRole("button", { name: "Готово" }));
      await waitFor(() =>
        expect(
          screen.queryByRole("textbox", { name: "Поиск товаров и групп" }),
        ).not.toBeInTheDocument(),
      );
    }

    it("показывает поле «Товар» только в «Трата» и не учитывает его в других режимах", async () => {
      const { wrapper } = setupProducts(() => positionSumResult(DAY_BUCKETS));
      render(<AnalyticsPage />, { wrapper });
      await screen.findByText("По всем категориям");

      await userEvent.click(screen.getByRole("button", { name: "Фильтры" }));
      let dialog = await screen.findByRole("dialog", { name: "Фильтры" });
      expect(within(dialog).queryByRole("button", { name: "Товар" })).not.toBeInTheDocument();
      await userEvent.click(within(dialog).getByRole("button", { name: "Сбросить" }));

      await userEvent.click(
        within(screen.getByRole("radiogroup", { name: "Направление" })).getByText("Доход"),
      );
      await userEvent.click(
        within(screen.getByRole("radiogroup", { name: "Режим" })).getByText("Пополнения"),
      );
      await userEvent.click(screen.getByRole("button", { name: "Фильтры" }));
      dialog = await screen.findByRole("dialog", { name: "Фильтры" });
      expect(within(dialog).queryByRole("button", { name: "Товар" })).not.toBeInTheDocument();
    });

    it("переключает источник данных на /analytics/positions и сохраняет выбор при смене режима", async () => {
      const { api, wrapper } = setupProducts(() => positionSumResult(DAY_BUCKETS));
      render(<AnalyticsPage />, { wrapper });
      const dialog = await openSpendingFilters();
      await chooseMilk(dialog);
      expect(within(dialog).getByText("Молоко 3,2%")).toBeInTheDocument();
      await userEvent.click(within(dialog).getByRole("button", { name: "Применить" }));
      await waitFor(() => expect(dialog).not.toBeVisible());

      await waitFor(() =>
        expect(positionRequests(api).at(-1)?.query).toMatchObject({
          mode: "sum",
          product_ids: "p-milk",
        }),
      );
      expect(analyticsRequests(api).at(-1)?.query?.group_by).toBe("day");
      const badge = screen
        .getByRole("button", { name: "Фильтры" })
        .closest(".ant-badge") as HTMLElement;
      expect(within(badge).getByText("1")).toBeInTheDocument();
      expect(await screen.findByText("Молоко 3,2%")).toBeInTheDocument();
      expect(await screen.findByText("Всего: 80.00 RUB")).toBeInTheDocument();
      expect(screen.getByRole("radio", { name: "Сумма" })).toBeChecked();

      await userEvent.click(
        within(screen.getByRole("radiogroup", { name: "Режим" })).getByText("Категории"),
      );
      await screen.findByText("По всем категориям");
      const before = positionRequests(api).length;
      await userEvent.click(
        within(screen.getByRole("radiogroup", { name: "Режим" })).getByText("Трата"),
      );
      await waitFor(() => expect(positionRequests(api).length).toBeGreaterThan(before));
      expect(positionRequests(api).at(-1)?.query?.product_ids).toBe("p-milk");
    });

    it("закрытие выбора возвращает в фильтры без потери черновика", async () => {
      const { api, wrapper } = setupProducts(() => positionSumResult(DAY_BUCKETS));
      render(<AnalyticsPage />, { wrapper });
      const dialog = await openSpendingFilters();
      const wallet = within(dialog).getByRole("combobox", { name: "Кошелёк" });
      const dropdown = await openSelectDropdown(wallet);
      await userEvent.click(within(dropdown).getByText("Наличные"));
      await userEvent.click(within(dialog).getByRole("button", { name: "Товар" }));
      const picker = await findPicker();
      await userEvent.click(within(picker).getByRole("button", { name: "Close" }));
      const filters = await screen.findByRole("dialog", { name: "Фильтры" });
      await userEvent.click(within(filters).getByRole("button", { name: "Применить" }));
      await waitFor(() => expect(analyticsRequests(api).at(-1)?.query?.wallet_ids).toBe("w1"));
    });

    it("в режиме «Цена» показывает линию, выбор единицы и итоги", async () => {
      const { api, wrapper } = setupProducts((request) =>
        request.query?.mode === "price" ? positionPriceResult() : positionSumResult(DAY_BUCKETS),
      );
      render(<AnalyticsPage />, { wrapper });
      const dialog = await openSpendingFilters();
      await chooseMilk(dialog);
      await userEvent.click(within(dialog).getByRole("button", { name: "Применить" }));
      await screen.findByRole("radio", { name: "Сумма" });
      setMedia(DESKTOP_QUERY, true);
      await userEvent.click(screen.getByText("Цена"));
      expect(await screen.findByRole("img", { name: "График цены, RUB/кг" })).toBeInTheDocument();
      expect(screen.getByText("Цена, RUB/кг")).toBeInTheDocument();
      expect(screen.getByRole("combobox", { name: "Единица измерения" })).toBeInTheDocument();
      expect(screen.getByRole("table", { name: "Итоги цены" })).toBeInTheDocument();
      expect(screen.getByText(/Не учтено в цене/)).toBeInTheDocument();
      await waitFor(() =>
        expect(positionRequests(api).at(-1)?.query).toMatchObject({ mode: "price" }),
      );
      await userEvent.click(screen.getByRole("combobox", { name: "Единица измерения" }));
      await userEvent.click(await screen.findByText("RUB/шт (1)"));
      await waitFor(() =>
        expect(positionRequests(api).at(-1)?.query).toMatchObject({
          mode: "price",
          unit_kind: "шт",
        }),
      );

      await userEvent.click(screen.getByRole("checkbox", { name: /Не участвует в аналитике/ }));
      await waitFor(() =>
        expect(positionRequests(api).at(-1)?.query).toMatchObject({
          mode: "price",
          include_excluded: true,
        }),
      );
      expect(positionRequests(api).at(-1)?.query?.unit_kind).toBeUndefined();
    });

    it("показывает пустые состояния суммы и цены", async () => {
      const { wrapper } = setupProducts((request) =>
        request.query?.mode === "price"
          ? positionPriceResult({
              points: [],
              totals: null,
              available_unit_kinds: [],
              unpriced_without_unit: 2,
              unpriced_other_unit: 0,
            })
          : positionSumResult([]),
      );
      render(<AnalyticsPage />, { wrapper });
      const dialog = await openSpendingFilters();
      await chooseMilk(dialog);
      await userEvent.click(within(dialog).getByRole("button", { name: "Применить" }));
      expect(await screen.findByText("За выбранный период покупок нет")).toBeInTheDocument();
    });

    it("в цене без единиц предлагает переключиться на сумму", async () => {
      const { wrapper } = setupProducts((request) =>
        request.query?.mode === "price"
          ? positionPriceResult({
              points: [],
              totals: null,
              available_unit_kinds: [],
              unpriced_without_unit: 2,
              unpriced_other_unit: 0,
            })
          : positionSumResult(DAY_BUCKETS),
      );
      render(<AnalyticsPage />, { wrapper });
      const dialog = await openSpendingFilters();
      await chooseMilk(dialog);
      await userEvent.click(within(dialog).getByRole("button", { name: "Применить" }));
      await userEvent.click(await screen.findByText("Цена"));
      expect(
        await screen.findByText("Нет позиций с единицей измерения, цену посчитать нельзя"),
      ).toBeInTheDocument();
    });

    it("убирает устаревшие идентификаторы и показывает уведомление", async () => {
      const { api, wrapper } = setupProducts(() => positionSumResult(DAY_BUCKETS, ["p-milk"]));
      render(<AnalyticsPage />, { wrapper });
      const dialog = await openSpendingFilters();
      await chooseMilk(dialog);
      await userEvent.click(within(dialog).getByRole("button", { name: "Применить" }));
      expect(
        await screen.findByText("Часть выбора товаров больше не существует"),
      ).toBeInTheDocument();
      await waitFor(() => expect(positionRequests(api).length).toBeGreaterThan(0));
      await waitFor(() =>
        expect(analyticsRequests(api).at(-1)?.query).toMatchObject({ group_by: "day" }),
      );

      const again = await openSpendingFilters();
      await chooseMilk(again);
      await userEvent.click(within(again).getByRole("button", { name: "Применить" }));
      expect(
        await screen.findAllByText("Часть выбора товаров больше не существует"),
      ).not.toHaveLength(0);
      await waitFor(() =>
        expect(analyticsRequests(api).at(-1)?.query).toMatchObject({ group_by: "day" }),
      );
      expect(screen.queryByRole("radio", { name: "Сумма" })).not.toBeInTheDocument();
    });

    it("на телефоне итоги цены показаны списком", async () => {
      setMedia(DESKTOP_QUERY, false);
      const { wrapper } = setupProducts((request) =>
        request.query?.mode === "price" ? positionPriceResult() : positionSumResult(DAY_BUCKETS),
      );
      render(<AnalyticsPage />, { wrapper });
      const dialog = await openSpendingFilters();
      await chooseMilk(dialog);
      await userEvent.click(within(dialog).getByRole("button", { name: "Применить" }));
      await userEvent.click(await screen.findByText("Цена"));
      expect(await screen.findByLabelText("Итоги цены")).toBeInTheDocument();
      expect(screen.queryByRole("table", { name: "Итоги цены" })).not.toBeInTheDocument();
    });
  });
});
