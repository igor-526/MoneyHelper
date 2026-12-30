import { QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import dayjs from "dayjs";
import { type ReactNode, useState } from "react";
import { Link, MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { WorkspaceContext } from "@/features/workspaces/hooks/WorkspaceContext";
import { ApiError, ApiClientProvider } from "@/api";
import { createQueryClient } from "@/app/createQueryClient";
import { ToastProvider } from "@/app/ToastProvider";
import { type FakeHandler, FakeApiClient } from "@/test/FakeApiClient";
import { createToastSpy } from "@/test/toastSpy";
import { ExpenseDraftProvider } from "@/features/transactions/hooks/ExpenseDraftProvider";
import { DEFAULT_PAGE_SIZE } from "@/features/transactions/hooks/useTransactions";
import { TransactionsPage } from "./TransactionsPage";

const camera = vi.hoisted(() => ({
  read: undefined as ((value: string) => void) | undefined,
}));
vi.mock("@/features/transactions/hooks/useReceiptCamera", () => ({
  useReceiptCamera: (enabled: boolean, read: (value: string) => void) => {
    camera.read = enabled ? read : undefined;
    return () => {};
  },
}));
afterEach(() => {
  camera.read = undefined;
});

const TEST_WORKSPACE_ID = "workspace-1";
const OTHER_WORKSPACE_ID = "workspace-2";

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
    currency_id: "cur2",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: null,
  },
  {
    id: "w3",
    name: "РСХБ",
    workspace_count: 1,
    icon: "credit-card",
    currency_id: "cur2",
    auto_topup_category_id: "c1",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: null,
  },
];

const CURRENCIES = [
  { id: "cur1", code: "USD", name: "Доллар США", decimal_places: 2 },
  { id: "cur2", code: "RUB", name: "Российский рубль", decimal_places: 2 },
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
    name: "Бытовые товары",
    parent_id: null,
    icon: "coins",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: null,
  },
];

const TOPUP_LEGS_RUB = [{ currency_id: "cur1", amount: "10.00" }];

function operation(
  id: string,
  categoryId: string,
  legs: { currency_id: string; amount: string }[],
) {
  return {
    id,
    wallet_id: "w1",
    category_id: categoryId,
    legs,
    files: [],
    exclude_from_analytics: false,
    positions: [],
    workspace_amount: null,
    auto_topup_amount: null,
    linked_expense_id: null,
    comment: null,
    tags: [] as string[],
    occurred_at: "2026-03-01T12:00:00Z",
    created_at: "2026-03-01T12:00:00Z",
    updated_at: null,
  };
}

const TOPUPS = [operation("p1", "c1", TOPUP_LEGS_RUB)];
const EXPENSES = [operation("e1", "c2", [{ currency_id: "cur1", amount: "5.00" }])];

const WORKSPACE = {
  id: TEST_WORKSPACE_ID,
  name: "Основной",
  currency_id: "cur1",
  created_at: "2026-01-01T00:00:00Z",
  updated_at: null,
};

const TOPUPS_PATH = `/api/workspaces/${TEST_WORKSPACE_ID}/topups`;
const EXPENSES_PATH = `/api/workspaces/${TEST_WORKSPACE_ID}/transactions`;

function page(
  items: unknown[],
  overrides: Partial<{ total: number; limit: number; offset: number }> = {},
) {
  return {
    items,
    total: overrides.total ?? items.length,
    limit: overrides.limit ?? DEFAULT_PAGE_SIZE,
    offset: overrides.offset ?? 0,
  };
}

/** Обработчик по умолчанию: списки пополнений и расходов + нейтральный курс. */
function defaultHandler(
  overrides: Partial<{ topups: unknown[]; expenses: unknown[]; total: number }> = {},
): FakeHandler {
  let uploadedIndex = 0;
  return (request) => {
    if (request.method === "POST" && request.path.endsWith("/files")) {
      const formData = request.body as FormData | undefined;
      const uploaded = formData?.get("file");
      const filename = uploaded instanceof File ? uploaded.name : "receipt.png";
      uploadedIndex += 1;
      return {
        id: `file-${uploadedIndex}`,
        filename,
        content_type: uploaded instanceof File ? uploaded.type : "image/png",
        size_bytes: uploaded instanceof File ? uploaded.size : 6,
        url: `https://cdn.test/${filename}`,
        is_image: true,
      };
    }
    if (request.path === TOPUPS_PATH) return page(overrides.topups ?? TOPUPS, overrides);
    if (request.path === EXPENSES_PATH) return page(overrides.expenses ?? EXPENSES, overrides);
    return page([]);
  };
}

function withFixtures(handler: FakeHandler): FakeHandler {
  return (request) => {
    if (request.path === "/api/workspaces")
      return page([WORKSPACE, { ...WORKSPACE, id: OTHER_WORKSPACE_ID }], { limit: 100 });
    if (request.path === `/api/workspaces/${TEST_WORKSPACE_ID}/wallets`)
      return page(WALLETS, { limit: 100 });
    if (request.path === "/api/currencies") return page(CURRENCIES, { limit: 100 });
    if (request.path === "/api/expense-position-units")
      return [
        { code: "кг", label: "Килограмм", aliases: [], base_code: "кг", factor: "1" },
        { code: "шт", label: "Штука", aliases: [], base_code: "шт", factor: "1" },
      ];
    if (request.path === `/api/workspaces/${TEST_WORKSPACE_ID}/categories`) {
      const type = request.query?.type as string | undefined;
      const items = type ? CATEGORIES.filter((c) => c.type === type) : CATEGORIES;
      return page(items, { limit: 100 });
    }
    if (request.path === `/api/workspaces/${TEST_WORKSPACE_ID}/tags`) {
      if (request.query?.type === "expense") return { items: ["поездка", "обед"] };
      if (request.query?.type === "income") return { items: ["обмен", "бонус"] };
      return { items: ["бонус", "обед", "обмен", "поездка"] };
    }
    if (request.path.endsWith("/rates")) {
      return { workspace_currency_id: "cur1", wallet_currency_id: "cur1", rate: "1" };
    }
    return handler(request);
  };
}

function LocationProbe() {
  const location = useLocation();
  return <output data-testid="location" hidden>{`${location.pathname}${location.search}`}</output>;
}

function setup(handler: FakeHandler, path = "/transactions?tab=topup", sessionControls = false) {
  const api = new FakeApiClient(withFixtures(handler));
  const toast = createToastSpy();
  const client = createQueryClient(toast);
  const Wrapper = ({ children }: { children: ReactNode }) => {
    const [workspace, setWorkspace] = useState(TEST_WORKSPACE_ID);
    return (
      <QueryClientProvider client={client}>
        <ApiClientProvider client={api}>
          <WorkspaceContext.Provider value={workspace}>
            <ToastProvider>
              <ExpenseDraftProvider>
                <MemoryRouter initialEntries={[path]}>
                  <LocationProbe />
                  {sessionControls && (
                    <>
                      <Link to="/transactions?tab=expense">Открыть расходы</Link>
                      <Link to="/other">Другой раздел</Link>
                      <button type="button" onClick={() => setWorkspace(TEST_WORKSPACE_ID)}>
                        Первый воркспейс
                      </button>
                      <button type="button" onClick={() => setWorkspace(OTHER_WORKSPACE_ID)}>
                        Второй воркспейс
                      </button>
                    </>
                  )}
                  <Routes>
                    <Route path="/transactions" element={children} />
                    <Route path="/other" element={<p>Другая страница</p>} />
                  </Routes>
                </MemoryRouter>
              </ExpenseDraftProvider>
            </ToastProvider>
          </WorkspaceContext.Provider>
        </ApiClientProvider>
      </QueryClientProvider>
    );
  };
  return { api, toast, wrapper: Wrapper };
}

function requestsTo(api: FakeApiClient, path: string) {
  return api.requests.filter((r) => r.path === path && r.method === "GET");
}

/** Опция ищется внутри последнего выпадающего списка, а не по всему документу (тексты дублируют карточки). */
async function chooseFromDropdown(combobox: HTMLElement, optionLabel: string) {
  if (combobox.getAttribute("aria-expanded") !== "true") await userEvent.click(combobox);
  const dropdown = await waitFor(() => {
    const nodes = document.querySelectorAll(
      ".ant-select-dropdown:not(.ant-select-dropdown-hidden)",
    );
    if (nodes.length === 0) throw new Error("Выпадающий список ещё не отрисован");
    return nodes[nodes.length - 1] as HTMLElement;
  });
  await userEvent.click(within(dropdown).getByText(optionLabel));
}

async function openFilters(): Promise<HTMLElement> {
  await userEvent.click(screen.getByRole("button", { name: "Фильтры" }));
  return screen.findByRole("dialog");
}

/** Один фильтр через окно фильтров: открыть, выбрать значение, «Применить». */
async function chooseOption(comboboxName: string, optionLabel: string) {
  const dialog = await openFilters();
  await chooseFromDropdown(
    within(dialog).getByRole("combobox", { name: comboboxName }),
    optionLabel,
  );
  await userEvent.click(within(dialog).getByRole("button", { name: "Применить" }));
  await waitFor(() => expect(dialog).not.toBeVisible());
}

function operationTabs(): HTMLElement {
  return screen.getByRole("radiogroup", { name: "Тип операции" });
}

/** Поле формы (без `aria-label`) — combobox ищется по подписи `Form.Item`. */
async function fillFormOption(labelText: string, optionLabel: string) {
  const dialog = screen.getByRole("dialog");
  const label = within(dialog).getByText(labelText);
  const formItem = label.closest(".ant-form-item") as HTMLElement;
  await chooseFromDropdown(within(formItem).getByRole("combobox"), optionLabel);
}

async function openTab(name: "Пополнение" | "Расход") {
  // Радио-инпут `Segmented` скрыт (`pointer-events: none`), клик идёт по видимой подписи.
  await userEvent.click(within(operationTabs()).getByText(name));
}

async function goToPage(pageNumber: number) {
  await userEvent.click(screen.getByRole("button", { name: String(pageNumber) }));
}

async function confirmDeleteInForm() {
  const dialog = await screen.findByRole("dialog");
  await userEvent.click(within(dialog).getByRole("button", { name: "Удалить" }));
  const popup = await screen.findByRole("tooltip");
  await userEvent.click(within(popup).getByRole("button", { name: "Удалить" }));
}

describe("TransactionsPage", () => {
  it("поиск передаётся вместе с фильтром и сбрасывает страницу", async () => {
    const { api, wrapper } = setup(defaultHandler({ total: 100 }));
    render(<TransactionsPage />, { wrapper });
    await screen.findByText("Зарплата");
    await chooseOption("Кошелёк", "Карта");
    await goToPage(2);
    fireEvent.change(screen.getByRole("textbox", { name: "Поиск по описанию" }), {
      target: { value: "кофе" },
    });
    await waitFor(() =>
      expect(requestsTo(api, TOPUPS_PATH).at(-1)).toMatchObject({
        query: { wallet_ids: "w2", comment_query: "кофе", offset: 0 },
      }),
    );
  });

  it("по умолчанию открыта вкладка «Расход» со списком расходов", async () => {
    const { api, wrapper } = setup(defaultHandler(), "/transactions");
    render(<TransactionsPage />, { wrapper });

    expect(await screen.findByText("Продукты")).toBeInTheDocument();
    expect(within(operationTabs()).getByRole("radio", { name: "Расход" })).toBeChecked();
    expect(requestsTo(api, TOPUPS_PATH)).toHaveLength(0);
  });

  it("неизвестное значение ?tab= открывает вкладку по умолчанию", async () => {
    const { wrapper } = setup(defaultHandler(), "/transactions?tab=unknown");
    render(<TransactionsPage />, { wrapper });

    expect(await screen.findByText("Продукты")).toBeInTheDocument();
  });

  it("вкладка из ?tab=topup открывается сразу", async () => {
    const { wrapper } = setup(defaultHandler(), "/transactions?tab=topup");
    render(<TransactionsPage />, { wrapper });

    expect(await screen.findByText("Зарплата")).toBeInTheDocument();
  });

  it("переключение на «Расход» загружает расходы из /transactions", async () => {
    const { api, wrapper } = setup(defaultHandler());
    render(<TransactionsPage />, { wrapper });
    await screen.findByText("Зарплата");

    await openTab("Расход");

    expect(await screen.findByText("Продукты")).toBeInTheDocument();
    expect(requestsTo(api, EXPENSES_PATH)[0]?.query).not.toHaveProperty("type");
  });

  it("вкладка из ?tab=expense открывается сразу", async () => {
    const { wrapper } = setup(defaultHandler(), "/transactions?tab=expense");
    render(<TransactionsPage />, { wrapper });

    expect(await screen.findByText("Продукты")).toBeInTheDocument();
  });

  it("фильтр категории показывает только категории типа вкладки", async () => {
    const { wrapper } = setup(defaultHandler());
    render(<TransactionsPage />, { wrapper });
    await screen.findByText("Зарплата");

    const dialog = await openFilters();
    await userEvent.click(within(dialog).getByRole("combobox", { name: "Категория" }));
    const dropdown = await waitFor(() => {
      const nodes = document.querySelectorAll(
        ".ant-select-dropdown:not(.ant-select-dropdown-hidden)",
      );
      if (nodes.length === 0) throw new Error("не отрисован");
      return nodes[nodes.length - 1] as HTMLElement;
    });

    expect(within(dropdown).getByText("Зарплата")).toBeInTheDocument();
    expect(within(dropdown).queryByText("Продукты")).not.toBeInTheDocument();
  });

  it("пагинация каждой вкладки сохраняется независимо при переключении", async () => {
    const { api, wrapper } = setup(defaultHandler({ total: 40 }));
    render(<TransactionsPage />, { wrapper });
    await screen.findByText("Зарплата");

    await goToPage(2);
    await waitFor(() =>
      expect(requestsTo(api, TOPUPS_PATH).at(-1)).toMatchObject({
        query: { offset: DEFAULT_PAGE_SIZE },
      }),
    );

    await openTab("Расход");
    await screen.findByText("Продукты");
    expect(requestsTo(api, EXPENSES_PATH).at(-1)).toMatchObject({
      query: { offset: 0 },
    });

    await openTab("Пополнение");
    await screen.findByText("Зарплата");
    expect(requestsTo(api, TOPUPS_PATH).at(-1)).toMatchObject({
      query: { offset: DEFAULT_PAGE_SIZE },
    });
  });

  it("в обычном режиме разносит кнопки выбора влево и добавления вправо", async () => {
    const { wrapper } = setup(defaultHandler(), "/transactions?tab=expense");
    render(<TransactionsPage />, { wrapper });
    await screen.findByText("Продукты");

    const selectButton = screen.getByRole("button", { name: "Выбрать операции" });
    const addButton = screen.getByRole("button", { name: "Добавить" });
    expect(selectButton.compareDocumentPosition(addButton)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    expect(addButton.parentElement).toHaveStyle({ marginInlineStart: "auto" });
  });

  it("при отсутствии выбираемых операций скрывает кнопку выбора и прижимает кнопку добавления вправо", async () => {
    const { wrapper } = setup(defaultHandler({ expenses: [] }), "/transactions?tab=expense");
    render(<TransactionsPage />, { wrapper });
    await screen.findByText("Расходов пока нет");

    expect(screen.queryByRole("button", { name: "Выбрать операции" })).not.toBeInTheDocument();
    const addButton = screen.getByRole("button", { name: "Добавить" });
    expect(addButton.parentElement).toHaveStyle({ marginInlineStart: "auto" });
  });

  it("фильтры вкладки сохраняются при переключении вкладок", async () => {
    const { wrapper } = setup(defaultHandler());
    render(<TransactionsPage />, { wrapper });
    await screen.findByText("Зарплата");
    await chooseOption("Кошелёк", "Карта");

    await openTab("Расход");
    await screen.findByText("Продукты");
    await openTab("Пополнение");

    const dialog = await openFilters();
    await userEvent.click(within(dialog).getByRole("combobox", { name: "Кошелёк" }));
    expect(
      await screen.findByText("Карта", { selector: ".ant-select-item-option-selected *" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByText("Наличные", { selector: ".ant-select-item-option-selected *" }),
    ).not.toBeInTheDocument();
  });

  it("на основном экране фильтров нет, они открываются кнопкой на панели вкладок", async () => {
    const { wrapper } = setup(defaultHandler());
    render(<TransactionsPage />, { wrapper });
    await screen.findByText("Зарплата");

    expect(screen.queryByRole("combobox", { name: "Кошелёк" })).not.toBeInTheDocument();
    expect(screen.queryByPlaceholderText("Дата от")).not.toBeInTheDocument();

    const dialog = await openFilters();
    expect(within(dialog).getByRole("combobox", { name: "Кошелёк" })).toBeInTheDocument();
    expect(within(dialog).getByRole("combobox", { name: "Категория" })).toBeInTheDocument();
    expect(within(dialog).getByLabelText("Дата от")).toBeInTheDocument();
  });

  it("изменения в окне применяются только по «Применить»", async () => {
    const { api, wrapper } = setup(defaultHandler());
    render(<TransactionsPage />, { wrapper });
    await screen.findByText("Зарплата");
    const before = requestsTo(api, TOPUPS_PATH).length;

    const dialog = await openFilters();
    await chooseFromDropdown(within(dialog).getByRole("combobox", { name: "Кошелёк" }), "Карта");
    expect(requestsTo(api, TOPUPS_PATH)).toHaveLength(before);

    await userEvent.click(within(dialog).getByRole("button", { name: "Применить" }));

    await waitFor(() =>
      expect(requestsTo(api, TOPUPS_PATH).at(-1)).toMatchObject({ query: { wallet_ids: "w2" } }),
    );
  });

  it("закрытие окна без «Применить» не меняет фильтры", async () => {
    const { api, wrapper } = setup(defaultHandler());
    render(<TransactionsPage />, { wrapper });
    await screen.findByText("Зарплата");

    const dialog = await openFilters();
    await chooseFromDropdown(within(dialog).getByRole("combobox", { name: "Кошелёк" }), "Карта");
    await userEvent.click(within(dialog).getByRole("button", { name: /Close|Закрыть/ }));

    expect(requestsTo(api, TOPUPS_PATH).every((r) => r.query?.wallet_ids === undefined)).toBe(true);
  });

  it("«Сбросить» снимает все фильтры вкладки и закрывает окно", async () => {
    const { api, wrapper } = setup(defaultHandler());
    render(<TransactionsPage />, { wrapper });
    await screen.findByText("Зарплата");
    await chooseOption("Кошелёк", "Карта");
    await waitFor(() =>
      expect(requestsTo(api, TOPUPS_PATH).at(-1)).toMatchObject({ query: { wallet_ids: "w2" } }),
    );

    const dialog = await openFilters();
    await userEvent.click(within(dialog).getByRole("button", { name: "Сбросить" }));

    await waitFor(() =>
      expect(requestsTo(api, TOPUPS_PATH).at(-1)?.query?.wallet_ids).toBeUndefined(),
    );
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("на кнопке фильтров виден счётчик заданных фильтров", async () => {
    const { wrapper } = setup(defaultHandler());
    render(<TransactionsPage />, { wrapper });
    await screen.findByText("Зарплата");
    await chooseOption("Кошелёк", "Карта");

    const badge = screen
      .getByRole("button", { name: "Фильтры" })
      .closest(".ant-badge") as HTMLElement;
    expect(await within(badge).findByText("1")).toBeInTheDocument();
  });

  it("ссылки и вкладки переводов нет", async () => {
    const { wrapper } = setup(defaultHandler());
    render(<TransactionsPage />, { wrapper });
    await screen.findByText("Зарплата");

    expect(screen.queryByText("Переводы")).not.toBeInTheDocument();
    expect(screen.queryByRole("tab")).not.toBeInTheDocument();
    expect(
      within(operationTabs())
        .getAllByRole("radio")
        .map((tab) => tab.closest("label")?.textContent),
    ).toEqual(["Расход", "Пополнение"]);
  });

  it("устаревший tab=transfer открывает расход", async () => {
    const { wrapper } = setup(defaultHandler(), "/transactions?tab=transfer");
    render(<TransactionsPage />, { wrapper });

    expect(await screen.findByText("Продукты")).toBeInTheDocument();
    expect(within(operationTabs()).getByRole("radio", { name: "Расход" })).toBeChecked();
  });

  it("пустая вкладка «Пополнение» показывает EmptyState, действие открывает форму пополнения", async () => {
    const { wrapper } = setup(defaultHandler({ topups: [] }));
    render(<TransactionsPage />, { wrapper });

    expect(await screen.findByText("Пополнений пока нет")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Добавить" }));

    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("Создать пополнение")).toBeInTheDocument();
  });

  it("пустая вкладка «Расход» показывает EmptyState, действие открывает форму расхода", async () => {
    const { wrapper } = setup(defaultHandler({ expenses: [] }), "/transactions?tab=expense");
    render(<TransactionsPage />, { wrapper });

    expect(await screen.findByText("Расходов пока нет")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Добавить" }));

    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("Создать расход")).toBeInTheDocument();
  });

  it("кнопка «Добавить» открывает форму своей вкладки", async () => {
    const { wrapper } = setup(defaultHandler());
    render(<TransactionsPage />, { wrapper });
    await screen.findByText("Зарплата");

    const add = screen.getByRole("button", { name: "Добавить" });
    expect(add).toHaveTextContent(/^$/);
    expect(add.querySelector('[data-icon="plus"]')).toBeInTheDocument();
    await userEvent.click(add);

    expect(await screen.findByText("Создать пополнение")).toBeInTheDocument();
  });

  it("карточка пополнения с двумя ногами показывает обе суммы", async () => {
    const two = operation("p2", "c1", [
      { currency_id: "cur1", amount: "10.00" },
      { currency_id: "cur2", amount: "20.00" },
    ]);
    const { wrapper } = setup(defaultHandler({ topups: [two] }));
    render(<TransactionsPage />, { wrapper });

    expect(await screen.findByText("10.00 USD")).toBeInTheDocument();
    expect(screen.getByText("20.00 RUB")).toBeInTheDocument();
  });

  it("фильтр по кошельку передаёт wallet_id и сбрасывает страницу на 1", async () => {
    const { api, wrapper } = setup(defaultHandler({ total: 40 }));
    render(<TransactionsPage />, { wrapper });
    await screen.findByText("Зарплата");

    await goToPage(2);
    await waitFor(() =>
      expect(requestsTo(api, TOPUPS_PATH).at(-1)).toMatchObject({
        query: { offset: DEFAULT_PAGE_SIZE },
      }),
    );

    await chooseOption("Кошелёк", "Наличные");

    await waitFor(() =>
      expect(requestsTo(api, TOPUPS_PATH).at(-1)).toMatchObject({
        query: { wallet_ids: "w1", offset: 0 },
      }),
    );
  });

  it("фильтры категории и дат передаются в запрос расходов", async () => {
    const { api, wrapper } = setup(defaultHandler(), "/transactions?tab=expense");
    render(<TransactionsPage />, { wrapper });
    await screen.findByText("Продукты");

    const dialog = await openFilters();
    await chooseFromDropdown(
      within(dialog).getByRole("combobox", { name: "Категория" }),
      "Продукты",
    );
    fireEvent.change(within(dialog).getByLabelText("Дата от"), { target: { value: "2026-03-01" } });
    await userEvent.keyboard("{Enter}");
    fireEvent.change(within(dialog).getByLabelText("Дата до"), { target: { value: "2026-03-10" } });
    await userEvent.keyboard("{Enter}");
    await userEvent.click(within(dialog).getByRole("button", { name: "Применить" }));

    await waitFor(() =>
      expect(requestsTo(api, EXPENSES_PATH).at(-1)).toMatchObject({
        query: {
          category_ids: "c2",
          date_from: dayjs("2026-03-01").startOf("day").format("YYYY-MM-DDTHH:mm:ss"),
          date_to: dayjs("2026-03-10").endOf("day").format("YYYY-MM-DDTHH:mm:ss"),
        },
      }),
    );
  });

  it("баланс не запрашивается при конкретном фильтре «Кошелёк»", async () => {
    const { api, wrapper } = setup(defaultHandler());
    render(<TransactionsPage />, { wrapper });
    await screen.findByText("Зарплата");

    await chooseOption("Кошелёк", "Наличные");
    await waitFor(() => expect(api.requests.some((r) => r.path.endsWith("/balances"))).toBe(false));
  });

  it("нажатие на карточку пополнения открывает форму редактирования пополнения", async () => {
    const { wrapper } = setup(defaultHandler());
    render(<TransactionsPage />, { wrapper });

    await userEvent.click(await screen.findByText("Зарплата"));
    expect(await screen.findByText("Редактировать пополнение")).toBeInTheDocument();
  });

  it("нажатие на карточку расхода открывает форму редактирования расхода", async () => {
    const { wrapper } = setup(defaultHandler(), "/transactions?tab=expense");
    render(<TransactionsPage />, { wrapper });

    await userEvent.click(await screen.findByText("Продукты"));
    expect(await screen.findByText("Редактировать расход")).toBeInTheDocument();
  });

  it("ошибка загрузки показывает toast (общий обработчик)", async () => {
    const { toast, wrapper } = setup(() => {
      throw new ApiError({ kind: "not_found", status: 404, detail: "Не найдено" });
    });
    render(<TransactionsPage />, { wrapper });

    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Не найдено"));
  });

  it("сквозной сценарий пополнения: создание в другой валюте (две ноги), редактирование, удаление", async () => {
    let items: unknown[] = [];
    const handler: FakeHandler = (request) => {
      if (request.path === TOPUPS_PATH && request.method === "POST") {
        const body = request.body as {
          wallet_id: string;
          category_id: string;
          legs: unknown[];
        };
        const created = {
          ...operation("new1", body.category_id, body.legs as never),
          wallet_id: body.wallet_id,
        };
        items = [created];
        return created;
      }
      if (request.path === `${TOPUPS_PATH}/new1` && request.method === "PUT") {
        const body = request.body as { legs: unknown[] };
        items = [{ ...(items[0] as object), legs: body.legs }];
        return items[0];
      }
      if (request.path === `${TOPUPS_PATH}/new1` && request.method === "DELETE") {
        items = [];
        return undefined;
      }
      return page(items);
    };
    const { wrapper } = setup(handler);
    render(<TransactionsPage />, { wrapper });

    expect(await screen.findByText("Пополнений пока нет")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Добавить" }));
    await fillFormOption("Кошелёк", "Карта");
    let dialog = screen.getByRole("dialog");
    await userEvent.type(within(dialog).getByLabelText("Сумма (USD)"), "10000");
    await userEvent.type(within(dialog).getByLabelText("Сумма (RUB)"), "780");
    await fillFormOption("Категория", "Зарплата");
    await userEvent.click(within(dialog).getByRole("button", { name: "Создать" }));

    expect(await screen.findByText("10000 USD")).toBeInTheDocument();
    expect(screen.getByText("780 RUB")).toBeInTheDocument();

    await userEvent.click(screen.getByText("10000 USD"));
    dialog = await screen.findByRole("dialog");
    await waitFor(() => expect(within(dialog).getByLabelText("Сумма (RUB)")).toHaveValue("780"));
    await userEvent.clear(within(dialog).getByLabelText("Сумма (RUB)"));
    await userEvent.type(within(dialog).getByLabelText("Сумма (RUB)"), "800");
    await userEvent.click(within(dialog).getByRole("button", { name: "Сохранить" }));

    expect(await screen.findByText("800 RUB")).toBeInTheDocument();

    await userEvent.click(screen.getByText("800 RUB"));
    await confirmDeleteInForm();
    expect(await screen.findByText("Пополнений пока нет")).toBeInTheDocument();
  });

  it("сквозной сценарий расхода: создание, редактирование, удаление", async () => {
    let items: unknown[] = [];
    const handler: FakeHandler = (request) => {
      if (request.path === EXPENSES_PATH && request.method === "POST") {
        const body = request.body as { wallet_id: string; category_id: string; amount: string };
        const created = {
          ...operation("new1", body.category_id, [{ currency_id: "cur1", amount: body.amount }]),
          wallet_id: body.wallet_id,
        };
        items = [created];
        return created;
      }
      if (request.path === `${EXPENSES_PATH}/new1` && request.method === "PUT") {
        const body = request.body as { amount: string };
        items = [{ ...(items[0] as object), legs: [{ currency_id: "cur1", amount: body.amount }] }];
        return items[0];
      }
      if (request.path === `${EXPENSES_PATH}/new1` && request.method === "DELETE") {
        items = [];
        return undefined;
      }
      return page(items);
    };
    const { wrapper } = setup(handler, "/transactions?tab=expense");
    render(<TransactionsPage />, { wrapper });

    expect(await screen.findByText("Расходов пока нет")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Добавить" }));
    await fillFormOption("Кошелёк", "Наличные");
    await fillFormOption("Категория", "Продукты");
    let dialog = screen.getByRole("dialog");
    await userEvent.type(within(dialog).getByLabelText("Сумма (USD)"), "10");
    await userEvent.click(within(dialog).getByRole("button", { name: "Создать" }));

    expect(await screen.findByText("10 USD")).toBeInTheDocument();

    await userEvent.click(screen.getByText("10 USD"));
    dialog = await screen.findByRole("dialog");
    await waitFor(() => expect(within(dialog).getByLabelText("Сумма (USD)")).toHaveValue("10"));
    await userEvent.clear(within(dialog).getByLabelText("Сумма (USD)"));
    await userEvent.type(within(dialog).getByLabelText("Сумма (USD)"), "20");
    await userEvent.click(within(dialog).getByRole("button", { name: "Сохранить" }));

    expect(await screen.findByText("20 USD")).toBeInTheDocument();

    await userEvent.click(screen.getByText("20 USD"));
    await confirmDeleteInForm();
    expect(await screen.findByText("Расходов пока нет")).toBeInTheDocument();
  });

  it("создание операции перезапрашивает курс выбранного кошелька без запроса баланса", async () => {
    let items: unknown[] = [];
    const handler: FakeHandler = (request) => {
      if (request.path === TOPUPS_PATH && request.method === "POST") {
        const body = request.body as { category_id: string; legs: unknown[] };
        items = [operation("new1", body.category_id, body.legs as never)];
        return items[0];
      }
      if (request.path.endsWith("/rates")) {
        return { workspace_currency_id: "cur1", wallet_currency_id: "cur1", rate: "1" };
      }
      return page(items);
    };
    const { api, wrapper } = setup(handler);
    render(<TransactionsPage />, { wrapper });
    await screen.findByText("Пополнений пока нет");

    await chooseOption("Кошелёк", "Наличные");
    const balanceCount = () => api.requests.filter((r) => r.path.endsWith("/balances")).length;
    const rateCount = () => api.requests.filter((r) => r.path.endsWith("/rates")).length;
    await waitFor(() => expect(rateCount()).toBe(1));
    expect(balanceCount()).toBe(0);
    const ratesBefore = rateCount();

    await userEvent.click(screen.getByRole("button", { name: "Добавить" }));
    await fillFormOption("Кошелёк", "Наличные");
    await fillFormOption("Категория", "Зарплата");
    const dialog = screen.getByRole("dialog");
    await userEvent.type(within(dialog).getByLabelText("Сумма (USD)"), "10");
    await userEvent.click(within(dialog).getByRole("button", { name: "Создать" }));

    await waitFor(() => expect(rateCount()).toBeGreaterThan(ratesBefore));
    expect(balanceCount()).toBe(0);
  });
});

it("открывает связанный расход из списка автопополнений", async () => {
  const expenses = [
    {
      ...operation("linked", "c2", [{ currency_id: "cur2", amount: "3.00" }]),
      wallet_id: "w2",
      workspace_amount: "36.00",
    },
  ];
  const linkedTopup = {
    ...operation("auto", "c1", [
      { currency_id: "cur1", amount: "36.00" },
      { currency_id: "cur2", amount: "3.00" },
    ]),
    wallet_id: "w2",
    linked_expense_id: "linked",
    workspace_amount: "36.00",
  };
  const fallback = defaultHandler({ topups: [linkedTopup], expenses });
  const { api, wrapper } = setup((request) =>
    request.path === `${EXPENSES_PATH}/linked` ? expenses[0] : fallback(request),
  );
  render(<TransactionsPage />, { wrapper });
  const link = await screen.findByRole("button", { name: "Открыть связанный расход" });
  expect(within(link).getByText("Автопополнение")).toBeInTheDocument();
  expect(within(link).getAllByText("36.00 USD")).toHaveLength(1);
  await userEvent.click(link);
  expect(await screen.findByRole("dialog", { name: "Редактировать расход" })).toBeInTheDocument();
  expect(within(operationTabs()).getByRole("radio", { name: "Расход" })).toBeChecked();
  expect(api.requests.find((request) => request.path === `${EXPENSES_PATH}/linked`)).toBeTruthy();
});

it("иконки управляют выбором, а снятие последней отметки возвращает обычный режим", async () => {
  const expenses = [...EXPENSES, operation("e2", "c2", [{ currency_id: "cur1", amount: "9.00" }])];
  const { wrapper } = setup(defaultHandler({ expenses }), "/transactions?tab=expense");
  render(<TransactionsPage />, { wrapper });

  const enterSelection = await screen.findByRole("button", { name: "Выбрать операции" });
  expect(enterSelection).toHaveTextContent(/^$/);
  expect(enterSelection.querySelector('[data-icon="list-checks"]')).toBeInTheDocument();
  await userEvent.click(enterSelection);

  const move = screen.getByRole("button", { name: "Перенести" });
  const addTags = screen.getByRole("button", { name: "Добавить теги" });
  const remove = screen.getByRole("button", { name: "Удалить" });
  const cancel = screen.getByRole("button", { name: "Отменить выбор" });
  expect(move).toHaveTextContent(/^$/);
  expect(addTags).toHaveTextContent(/^$/);
  expect(addTags.querySelector('[data-icon="tag"]')).toBeInTheDocument();
  expect(remove).toHaveTextContent(/^$/);
  expect(cancel).toHaveTextContent(/^$/);
  expect(move).toBeDisabled();
  expect(addTags).toBeDisabled();
  expect(remove).toBeDisabled();
  await userEvent.click(cancel);
  await userEvent.click(screen.getByRole("button", { name: "Выбрать операции" }));

  const first = screen.getByText("5.00 USD").closest('[role="button"]')!;
  const second = screen.getByText("9.00 USD").closest('[role="button"]')!;
  await userEvent.click(first);
  await userEvent.click(second);
  await userEvent.click(first);
  expect(screen.getByText("Выбрано: 1")).toBeInTheDocument();
  expect(second).toHaveAttribute("aria-pressed", "true");

  await userEvent.click(second);
  expect(screen.queryByText(/Выбрано:/)).not.toBeInTheDocument();
  expect(second).not.toHaveAttribute("aria-pressed");
  expect(screen.getByRole("button", { name: "Добавить" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Выбрать операции" })).toBeInTheDocument();
  await userEvent.click(second);
  expect(await screen.findByRole("dialog", { name: "Редактировать расход" })).toBeInTheDocument();
});

it("удержание выбирает операцию, а массовое удаление требует подтверждения", async () => {
  const expenses = [...EXPENSES, operation("e2", "c2", [{ currency_id: "cur1", amount: "9.00" }])];
  const fallback = defaultHandler({ expenses });
  const { api, wrapper } = setup((request) => {
    if (request.path.endsWith("/bulk/delete")) return undefined;
    return fallback(request);
  }, "/transactions?tab=expense");
  render(<TransactionsPage />, { wrapper });
  const first = (await screen.findByText("5.00 USD")).closest('[role="button"]')!;
  fireEvent(
    first,
    Object.assign(new Event("pointerdown", { bubbles: true }), {
      isPrimary: true,
      button: 0,
      clientX: 0,
      clientY: 0,
    }),
  );
  expect(await screen.findByText("Выбрано: 1")).toBeInTheDocument();
  fireEvent.pointerUp(first);
  fireEvent.click(first);
  expect(first).toHaveAttribute("aria-pressed", "true");
  await userEvent.click((await screen.findByText("9.00 USD")).closest('[role="button"]')!);
  expect(screen.getByText("Выбрано: 2")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Удалить" }));
  let dialog = await screen.findByRole("dialog", { name: "Удалить операции" });
  await userEvent.click(within(dialog).getByRole("button", { name: "Отмена" }));
  await waitFor(() => expect(dialog).not.toBeVisible());
  expect(api.requests.some((request) => request.path.endsWith("/bulk/delete"))).toBe(false);
  await userEvent.click(screen.getByRole("button", { name: "Удалить" }));
  dialog = await screen.findByRole("dialog", { name: "Удалить операции" });
  await userEvent.click(within(dialog).getByRole("button", { name: "Удалить" }));
  await waitFor(() =>
    expect(api.requests).toContainEqual(
      expect.objectContaining({
        method: "POST",
        path: `${EXPENSES_PATH}/bulk/delete`,
        body: { ids: ["e1", "e2"] },
      }),
    ),
  );
});

it("переносит выбранное ручное пополнение и пропускает автоматическое", async () => {
  const fallback = defaultHandler({
    topups: [
      ...TOPUPS,
      {
        ...operation("p2", "c1", TOPUP_LEGS_RUB),
        linked_expense_id: "e1",
      },
    ],
  });
  const { api, wrapper } = setup((request) => {
    if (request.path.endsWith("/bulk/move")) return undefined;
    return fallback(request);
  });
  render(<TransactionsPage />, { wrapper });
  await userEvent.click(await screen.findByRole("button", { name: "Выбрать операции" }));
  const automatic = screen.getByRole("button", { name: "Открыть связанный расход" });
  expect(automatic).toHaveAttribute("aria-disabled", "true");
  await userEvent.click(automatic);
  expect(screen.getByText("Выбрано: 0")).toBeInTheDocument();
  await userEvent.click(screen.getAllByText("10.00 USD")[0]!);
  await userEvent.click(screen.getByRole("button", { name: "Перенести" }));
  const dialog = await screen.findByRole("dialog", { name: "Перенести операции" });
  await chooseFromDropdown(
    within(dialog).getByRole("combobox", { name: "Новая категория" }),
    "Зарплата",
  );
  await userEvent.click(within(dialog).getByRole("button", { name: "Перенести" }));
  await waitFor(() =>
    expect(api.requests).toContainEqual(
      expect.objectContaining({
        method: "POST",
        path: `${TOPUPS_PATH}/bulk/move`,
        body: { ids: ["p1"], category_id: "c1" },
      }),
    ),
  );
});

const AI_CAPABILITY = `${EXPENSES_PATH}/ai/capability`;
const AI_PREVIEW = `${EXPENSES_PATH}/ai/preview`;
const AI_JOBS = `${EXPENSES_PATH}/ai/jobs`;
const AI_JOB = `${AI_JOBS}/job-1`;
const AI_RESULT_PATH = `${AI_JOB}/result`;
const AI_CONFIRM = `${AI_JOB}/confirm`;
const AI_BUTTON = "Варианты добавления";
const AI_DIALOG = "Распознать расходы с помощью ИИ";
const AI_ROW = {
  auto_topup_amount: null,
  category_id: "c2",
  amount: "12.00",
  comment: "Молоко, хлеб",
};
const AI_POSITION = {
  name: "Молоко",
  quantity: "0.35",
  unit: "кг",
  quantity_hint: null,
  amount: null,
  source_amount: "75000",
};
const AI_BLOCK = {
  id: "block-1",
  occurred_at: "2026-03-01",
  currency: "VND",
  receipt_total: "300000",
  needs_wallet_amount: false,
  items: [AI_ROW],
};
const AI_RESULT = {
  auto_topup_amount: null,
  auto_topup_currency: null,
  wallet_id: "w1",
  wallet_amount: "12.00",
  currency: "USD",
  blocks: [AI_BLOCK],
  warnings: [],
};

function aiJob(status: string) {
  return {
    job_id: "job-1",
    status,
    error_code: null,
    wallet_id: "w1",
    created_at: "2026-03-01T12:00:00Z",
    wallet_amount: "12.00",
    comment: null,
    refine_error_code: null,
  };
}

async function openAiForm() {
  await userEvent.click(await screen.findByRole("button", { name: AI_BUTTON }));
  await userEvent.click(await screen.findByRole("menuitem", { name: "AI чек" }));
  return within(await screen.findByRole("dialog", { name: AI_DIALOG }));
}

async function openAiReview() {
  await userEvent.click(await screen.findByRole("button", { name: "Проверить" }));
  return within(await screen.findByRole("dialog", { name: "Проверьте расходы" }));
}

function photo(name = "receipt.png") {
  return new File(["sample"], name, { type: "image/png" });
}

async function fillAiForm(form: ReturnType<typeof within>) {
  await chooseFromDropdown(form.getByRole("combobox", { name: "Кошелёк" }), "Наличные (USD)");
  await userEvent.upload(form.getByLabelText("Фотографии чеков"), photo());
  await form.findByRole("button", { name: "Удалить фото 1" });
}

describe("Распознавание расходов", () => {
  it("показывает запуск только на расходах и принимает необязательную сумму вместо даты и подсказки", async () => {
    const { api, wrapper } = setup((request) =>
      request.path === AI_CAPABILITY
        ? { enabled: true }
        : defaultHandler({ expenses: [] })(request),
    );
    render(<TransactionsPage />, { wrapper });
    await screen.findByText("Зарплата");
    expect(screen.queryByRole("button", { name: AI_BUTTON })).not.toBeInTheDocument();
    expect(requestsTo(api, AI_CAPABILITY)).toHaveLength(0);
    await openTab("Расход");
    const form = await openAiForm();
    expect(form.queryByLabelText("Дата")).not.toBeInTheDocument();
    expect(form.getByLabelText("Комментарий для ИИ")).toBeInTheDocument();
    await userEvent.click(form.getByRole("combobox", { name: "Кошелёк" }));
    expect(await screen.findByText("Наличные (USD)")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Создать кошелёк" })).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Подключить существующий кошелёк" }),
    ).not.toBeInTheDocument();
    await userEvent.click(screen.getByText("Наличные (USD)"));
    await userEvent.upload(form.getByLabelText("Фотографии чеков"), photo());
    await form.findByRole("button", { name: "Удалить фото 1" });
    expect(form.getByLabelText("Сумма списания (USD)")).toBeInTheDocument();
    expect(form.getByRole("button", { name: "Распознать" })).toBeEnabled();
  });

  it("оставляет обычное добавление основной частью двойной кнопки", async () => {
    const { wrapper } = setup(
      (request) =>
        request.path === AI_CAPABILITY
          ? { enabled: true }
          : defaultHandler({ expenses: [] })(request),
      "/transactions?tab=expense",
    );
    render(<TransactionsPage />, { wrapper });
    const options = await screen.findByRole("button", { name: AI_BUTTON });
    const add = screen.getByRole("button", { name: "Добавить" });
    expect(add.parentElement).toBe(options.parentElement);
    expect(add).toHaveClass("ant-btn-primary");
    expect(options).toHaveClass("ant-btn-default");
    expect(options).not.toHaveClass("ant-btn-primary");
    expect(options).toHaveAttribute("aria-haspopup", "menu");
    await userEvent.click(add);
    expect(await screen.findByRole("dialog", { name: "Создать расход" })).toBeInTheDocument();
  });

  it("для кошелька с автопополнением принимает обе валюты, но блокирует один эквивалент", async () => {
    const { api, wrapper } = setup((request) => {
      if (request.path === AI_CAPABILITY) return { enabled: true };
      if (request.path === AI_PREVIEW) return { job_id: "job-1" };
      return defaultHandler()(request);
    }, "/transactions?tab=expense");
    render(<TransactionsPage />, { wrapper });
    const form = await openAiForm();
    await chooseFromDropdown(form.getByRole("combobox", { name: "Кошелёк" }), "РСХБ (RUB)");
    await userEvent.upload(form.getByLabelText("Фотографии чеков"), photo());
    await form.findByRole("button", { name: "Удалить фото 1" });
    const main = form.getByLabelText("Сумма списания (RUB)");
    const equivalent = form.getByLabelText("Эквивалент (USD)");
    const submit = form.getByRole("button", { name: "Распознать" });
    expect(submit).toBeEnabled();
    fireEvent.change(equivalent, { target: { value: "12" } });
    expect(submit).toBeDisabled();
    expect(form.getByText("Сначала укажите сумму списания.")).toBeInTheDocument();
    fireEvent.change(main, { target: { value: "950" } });
    expect(submit).toBeEnabled();
    fireEvent.change(equivalent, { target: { value: "" } });
    expect(submit).toBeEnabled();
    fireEvent.change(equivalent, { target: { value: "12" } });
    await userEvent.click(submit);
    await waitFor(() =>
      expect(api.requests.find(({ path }) => path === AI_PREVIEW)?.body).toMatchObject({
        wallet_id: "w3",
        file_ids: ["file-1"],
        wallet_amount: "950",
        auto_topup_amount: "12",
      }),
    );
  });

  it("применяет ограничения размера и количества и позволяет удалить фото", async () => {
    const fallback = defaultHandler();
    const { api, wrapper } = setup(
      (request) => (request.path === AI_CAPABILITY ? { enabled: true } : fallback(request)),
      "/transactions?tab=expense",
    );
    render(<TransactionsPage />, { wrapper });
    const form = await openAiForm();
    const input = form.getByLabelText("Фотографии чеков");
    expect(input).toHaveStyle({ display: "none" });
    const oversized = photo();
    Object.defineProperty(oversized, "size", { value: 10_000_001 });
    await userEvent.upload(input, oversized);
    expect(form.queryByRole("button", { name: "Удалить фото 1" })).not.toBeInTheDocument();
    await userEvent.upload(input, [photo("1.png"), photo("2.png"), photo("3.png"), photo("4.png")]);
    expect(form.queryByRole("button", { name: "Удалить фото 1" })).not.toBeInTheDocument();
    await userEvent.upload(input, [photo("1.png"), photo("2.png"), photo("3.png")]);
    await form.findByRole("button", { name: "Удалить фото 3" });
    expect(form.getByRole("button", { name: "Добавить фото" })).toBeDisabled();
    await userEvent.click(form.getByRole("button", { name: "Удалить фото 1" }));
    expect(form.getByRole("button", { name: "Добавить фото" })).toBeEnabled();
    expect(api.requests.filter((r) => r.method === "DELETE")).toHaveLength(0);
  });

  it("блокирует кнопку «Распознать» во время загрузки фото и отправляет file_ids", async () => {
    let resolveUpload: (value: unknown) => void = () => {};
    const fallback = defaultHandler();
    const { api, wrapper } = setup((request) => {
      if (request.path === AI_CAPABILITY) return { enabled: true };
      if (request.method === "POST" && request.path.endsWith("/files")) {
        return new Promise((resolve) => {
          resolveUpload = resolve;
        });
      }
      if (request.path === AI_PREVIEW) return { job_id: "job-1" };
      return fallback(request);
    }, "/transactions?tab=expense");
    render(<TransactionsPage />, { wrapper });
    const form = await openAiForm();
    await chooseFromDropdown(form.getByRole("combobox", { name: "Кошелёк" }), "Наличные (USD)");
    await userEvent.upload(form.getByLabelText("Фотографии чеков"), photo("check.png"));

    const submit = form.getByRole("button", { name: "Распознать" });
    expect(submit).toBeDisabled();

    resolveUpload({
      id: "uploaded-photo-1",
      filename: "check.png",
      content_type: "image/png",
      size_bytes: 6,
      url: "https://cdn.test/check.png",
      is_image: true,
    });
    await waitFor(() => expect(submit).toBeEnabled());

    const img = form.getByRole("img", { name: "Фото 1: check.png" });
    expect(img).toHaveAttribute("src", "https://cdn.test/check.png");

    await userEvent.click(submit);
    await waitFor(() => expect(api.requests.some(({ path }) => path === AI_PREVIEW)).toBe(true));
    const previewBody = api.requests.find(({ path }) => path === AI_PREVIEW)?.body;
    expect(previewBody).toMatchObject({ wallet_id: "w1", file_ids: ["uploaded-photo-1"] });
    expect(previewBody).not.toHaveProperty("images");
  });

  it("сохраняет загрузку фото в черновике после закрытия формы и смены воркспейса", async () => {
    let resolveUpload: (value: unknown) => void = () => {};
    const fallback = defaultHandler();
    const { wrapper } = setup(
      (request) => {
        if (request.path.endsWith("/ai/capability")) return { enabled: true };
        if (request.method === "POST" && request.path.endsWith("/files")) {
          return new Promise((resolve) => {
            resolveUpload = resolve;
          });
        }
        return fallback(request);
      },
      "/transactions?tab=expense",
      true,
    );
    render(<TransactionsPage />, { wrapper });
    let form = await openAiForm();
    await chooseFromDropdown(form.getByRole("combobox", { name: "Кошелёк" }), "Наличные (USD)");
    await userEvent.upload(form.getByLabelText("Фотографии чеков"), photo("pending.png"));
    await userEvent.click(form.getByRole("button", { name: /Close|Закрыть/ }));
    form = await openAiForm();
    expect(form.getByText("pending.png")).toBeInTheDocument();
    expect(form.getByRole("button", { name: "Распознать" })).toBeDisabled();
    await userEvent.click(screen.getByRole("link", { name: "Другой раздел" }));
    await userEvent.click(screen.getByRole("button", { name: "Второй воркспейс" }));
    await act(async () => {
      resolveUpload({
        id: "late-photo",
        filename: "pending.png",
        content_type: "image/png",
        size_bytes: 6,
        url: "https://cdn.test/pending.png",
        is_image: true,
      });
    });
    await userEvent.click(screen.getByRole("link", { name: "Открыть расходы" }));
    form = await openAiForm();
    expect(form.queryByRole("button", { name: "Удалить фото 1" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Первый воркспейс" }));
    form = await openAiForm();
    expect(form.getByRole("img", { name: "Фото 1: pending.png" })).toHaveAttribute(
      "src",
      "https://cdn.test/pending.png",
    );
    expect(form.getByRole("button", { name: "Распознать" })).toBeEnabled();
  });

  it("хранит черновик при смене маршрута, восстанавливает снимок POST и закрывает форму после 202", async () => {
    let posts = 0;
    const fallback = defaultHandler();
    const { api, wrapper } = setup(
      (request) => {
        if (request.path.endsWith("/ai/capability")) return { enabled: true };
        if (request.path === AI_PREVIEW) {
          if (++posts === 1) throw new ApiError({ kind: "network", status: null });
          return { job_id: "job-1" };
        }
        if (request.path === AI_JOBS) return page(posts === 2 ? [aiJob("queued")] : []);
        return fallback(request);
      },
      "/transactions?tab=expense",
      true,
    );
    render(<TransactionsPage />, { wrapper });
    let form = await openAiForm();
    await fillAiForm(form);
    fireEvent.change(form.getByLabelText("Сумма списания (USD)"), { target: { value: "12.00" } });
    await userEvent.click(screen.getByRole("link", { name: "Другой раздел" }));
    await userEvent.click(screen.getByRole("button", { name: "Второй воркспейс" }));
    await userEvent.click(screen.getByRole("link", { name: "Открыть расходы" }));
    form = await openAiForm();
    expect(form.queryByRole("button", { name: "Удалить фото 1" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Первый воркспейс" }));
    form = await openAiForm();
    expect(form.getByRole("button", { name: "Удалить фото 1" })).toBeEnabled();
    expect(form.getByLabelText("Сумма списания (USD)")).toHaveValue("12.00");
    await userEvent.click(form.getByRole("button", { name: "Распознать" }));
    await form.findByRole("button", { name: "Повторить отправку" });
    await userEvent.click(form.getByRole("button", { name: /Close|Закрыть/ }));
    form = await openAiForm();
    await userEvent.click(form.getByRole("button", { name: "Повторить отправку" }));
    await screen.findByText("Ожидает в очереди");
    await waitFor(() =>
      expect(screen.queryByRole("dialog", { name: AI_DIALOG })).not.toBeInTheDocument(),
    );
    const uploads = api.requests.filter(({ path }) => path === AI_PREVIEW);
    expect(uploads).toHaveLength(2);
    expect(uploads[0]).toEqual(uploads[1]);
    expect(uploads[0]).toMatchObject({
      headers: { "Idempotency-Key": expect.any(String) },
      body: { wallet_id: "w1", file_ids: ["file-1"], category_ids: [], wallet_amount: "12.00" },
    });
    expect(requestsTo(api, AI_RESULT_PATH)).toHaveLength(0);
  });

  it("загружает найденное задание по клику, сохраняет правки и подтверждает с тем же ключом после сбоя", async () => {
    let confirmations = 0;
    let failSaving: (error: unknown) => void = () => {};
    const { api, wrapper } = setup(
      (request) => {
        if (request.path === AI_JOBS) return page(confirmations > 0 ? [] : [aiJob("succeeded")]);
        if (request.path === AI_RESULT_PATH)
          return {
            ...AI_RESULT,
            warnings: ["Распознанный итог отличается от печатного"],
            blocks: [
              {
                ...AI_BLOCK,
                items: [
                  {
                    ...AI_ROW,
                    positions: [
                      { ...AI_POSITION, quantity: null, unit: null, quantity_hint: "2 × 3" },
                      { ...AI_POSITION, name: "Хлеб" },
                    ],
                  },
                ],
              },
            ],
          };
        if (request.path === AI_CONFIRM) {
          if (++confirmations === 1)
            return new Promise((_resolve, reject) => {
              failSaving = reject;
            });
          return { ids: ["new"] };
        }
        return defaultHandler()(request);
      },
      "/transactions?tab=expense",
      true,
    );
    render(<TransactionsPage />, { wrapper });
    expect(await screen.findByText("Готово к проверке")).toBeInTheDocument();
    expect(requestsTo(api, AI_RESULT_PATH)).toHaveLength(0);
    let review = await openAiReview();
    await review.findByText(/Чеки на 300000 VND/);
    await chooseFromDropdown(
      review.getByRole("combobox", { name: "Категория расхода 1" }),
      "Бытовые товары",
    );
    await userEvent.click(review.getByRole("button", { name: "Добавить расходы" }));
    expect(await review.findByText("В чеке «2 × 3»")).toBeInTheDocument();
    expect(review.getAllByText("Исходная сумма 75000 VND")).toHaveLength(2);
    expect(review.getAllByLabelText("Сумма позиции (USD)")[0]).toHaveValue("");
    await userEvent.click(review.getByRole("button", { name: "Удалить позицию 2" }));
    fireEvent.change(review.getByLabelText("Наименование"), { target: { value: "Кефир" } });
    fireEvent.change(review.getByLabelText("Количество"), { target: { value: "1,5" } });
    fireEvent.change(review.getByLabelText("Сумма позиции (USD)"), { target: { value: "18" } });
    fireEvent.change(review.getByLabelText("Сумма (USD)"), { target: { value: "13.25" } });
    expect(review.getByText("Разница со списанием: 1.25 USD")).toBeInTheDocument();
    expect(review.getByRole("button", { name: "Добавить расходы" })).toBeDisabled();
    await userEvent.click(review.getByRole("button", { name: /Close|Закрыть/ }));
    review = await openAiReview();
    await userEvent.click(review.getByRole("button", { name: "Позиции (1)" }));
    expect(review.getByLabelText("Наименование")).toHaveValue("Кефир");
    expect(review.getByLabelText("Количество")).toHaveValue("1.5");
    expect(review.getByLabelText("Сумма (USD)")).toHaveValue("13.25");
    expect(requestsTo(api, AI_RESULT_PATH)).toHaveLength(1);
    fireEvent.change(review.getByLabelText("Сумма (USD)"), { target: { value: "12" } });
    await userEvent.click(review.getByRole("button", { name: "Добавить расходы" }));
    await waitFor(() => expect(confirmations).toBe(1));
    await userEvent.click(review.getByRole("button", { name: /Close|Закрыть/ }));
    await act(async () => failSaving(new ApiError({ kind: "network", status: null })));
    await userEvent.click(screen.getByRole("link", { name: "Другой раздел" }));
    await userEvent.click(screen.getByRole("link", { name: "Открыть расходы" }));
    await screen.findByText("Ожидает подтверждения сохранения");
    review = await openAiReview();
    await userEvent.click(await review.findByRole("button", { name: "Повторить сохранение" }));
    await waitFor(() => expect(screen.queryByText("Готово к проверке")).not.toBeInTheDocument());
    const attempts = api.requests.filter(({ path }) => path === AI_CONFIRM);
    expect(attempts).toHaveLength(2);
    expect(attempts[0]).toEqual(attempts[1]);
    expect(attempts[0]).toMatchObject({
      headers: { "Idempotency-Key": expect.any(String) },
      body: {
        blocks: [
          {
            id: "block-1",
            occurred_at: "2026-03-01",
            wallet_amount: "12.00",
            items: [
              {
                category_id: "c3",
                amount: "12",
                comment: null,
                positions: [{ name: "Кефир", quantity: "1.5", unit: null, amount: "18" }],
              },
            ],
          },
        ],
      },
    });
  });

  it("отправляет комментарий к заданию при распознавании", async () => {
    const { api, wrapper } = setup(
      (request) => {
        if (request.path === AI_CAPABILITY) return { enabled: true };
        if (request.path === AI_PREVIEW) return { job_id: "job-1" };
        if (request.path === AI_JOBS) return page([]);
        return defaultHandler()(request);
      },
      "/transactions?tab=expense",
      true,
    );
    render(<TransactionsPage />, { wrapper });
    const form = await openAiForm();
    await fillAiForm(form);
    fireEvent.change(form.getByLabelText("Комментарий для ИИ"), {
      target: { value: "  молоко в еду  " },
    });
    await userEvent.click(form.getByRole("button", { name: "Распознать" }));
    await waitFor(() => expect(api.requests.some(({ path }) => path === AI_PREVIEW)).toBe(true));
    expect(api.requests.find(({ path }) => path === AI_PREVIEW)).toMatchObject({
      body: { comment: "молоко в еду" },
    });
  });

  it("дорабатывает готовый результат замечанием и показывает новый результат", async () => {
    let refined = false;
    const { api, wrapper } = setup(
      (request) => {
        if (request.path === AI_JOBS) return page([aiJob("succeeded")]);
        if (request.path === AI_JOB) return aiJob("succeeded");
        if (request.path === AI_RESULT_PATH)
          return refined
            ? {
                ...AI_RESULT,
                blocks: [
                  {
                    ...AI_BLOCK,
                    items: [{ ...AI_ROW, positions: [{ ...AI_POSITION, name: "Исправлено" }] }],
                  },
                ],
              }
            : AI_RESULT;
        if (request.path === `${AI_JOB}/refine`) {
          refined = true;
          return { job_id: "job-1" };
        }
        return defaultHandler()(request);
      },
      "/transactions?tab=expense",
      true,
    );
    render(<TransactionsPage />, { wrapper });
    const review = await openAiReview();
    await review.findByText(/Чеки на 300000 VND/);
    expect(review.getByRole("button", { name: "Доработать" })).toBeDisabled();
    fireEvent.change(review.getByLabelText("Что исправить"), {
      target: { value: "  молоко в еду  " },
    });
    await userEvent.click(review.getByRole("button", { name: "Доработать" }));
    await waitFor(() =>
      expect(api.requests.find(({ path }) => path === `${AI_JOB}/refine`)).toMatchObject({
        method: "POST",
        body: { comment: "молоко в еду" },
      }),
    );
    await userEvent.click(await review.findByRole("button", { name: "Позиции (1)" }));
    expect(review.getByLabelText("Наименование")).toHaveValue("Исправлено");
  }, 30000);

  it.each([
    ["provider_error", "Сервис распознавания временно недоступен"],
    ["future_refine_error", "Не удалось доработать результат"],
  ])("возвращает ручные правки и замечание после ошибки доработки %s", async (code, reason) => {
    const refinePath = `${AI_JOB}/refine`;
    let rejectStatus: (value: unknown) => void = () => {};
    const { api, wrapper } = setup((request) => {
      if (request.path === AI_JOBS) return page([aiJob("succeeded")]);
      if (request.path === AI_JOB)
        return new Promise((resolve) => {
          rejectStatus = resolve;
        });
      if (request.path === AI_RESULT_PATH) {
        return {
          ...AI_RESULT,
          blocks: [
            {
              ...AI_BLOCK,
              items: [{ ...AI_ROW, positions: [AI_POSITION] }],
            },
          ],
        };
      }
      if (request.path === refinePath) return { job_id: "job-1" };
      return defaultHandler()(request);
    }, "/transactions?tab=expense");
    render(<TransactionsPage />, { wrapper });
    const review = await openAiReview();
    await userEvent.click(await review.findByRole("button", { name: "Позиции (1)" }));
    fireEvent.change(review.getByLabelText("Наименование"), { target: { value: "Кефир" } });
    fireEvent.change(review.getByLabelText("Сумма позиции (USD)"), { target: { value: "16" } });
    fireEvent.change(review.getByLabelText("Что исправить"), {
      target: { value: "Уточни товары" },
    });
    await userEvent.click(review.getByRole("button", { name: "Доработать" }));
    expect(await screen.findByText("Новый результат заменит ручные правки")).toBeInTheDocument();
    expect(api.requests.some(({ path }) => path === refinePath)).toBe(false);
    await userEvent.click(screen.getByRole("button", { name: "Отмена" }));
    expect(review.getByLabelText("Наименование")).toHaveValue("Кефир");
    await userEvent.click(review.getByRole("button", { name: "Доработать" }));
    await userEvent.click(await screen.findByRole("button", { name: "Доработать и заменить" }));
    expect(await review.findByText("Дорабатываем результат…")).toBeInTheDocument();
    await waitFor(() => expect(requestsTo(api, AI_JOB)).toHaveLength(1));
    await act(async () => rejectStatus({ ...aiJob("succeeded"), refine_error_code: code }));
    expect(
      await screen.findByText(
        `${reason}. Повторите отправку замечания позже. Показан предыдущий вариант.`,
      ),
    ).toBeInTheDocument();
    await userEvent.click(await review.findByRole("button", { name: "Позиции (1)" }));
    expect(review.getByLabelText("Наименование")).toHaveValue("Кефир");
    expect(review.getByLabelText("Сумма позиции (USD)")).toHaveValue("16");
    expect(review.getByLabelText("Что исправить")).toHaveValue("Уточни товары");
    expect(review.getByRole("button", { name: "Доработать" })).toBeEnabled();
    expect(requestsTo(api, AI_RESULT_PATH)).toHaveLength(1);
  });

  it("подтверждает расходы по чеку в другой валюте после удаления всех позиций", async () => {
    const { api, wrapper } = setup((request) => {
      if (request.path === AI_JOBS) return page([aiJob("succeeded")]);
      if (request.path === AI_RESULT_PATH)
        return {
          ...AI_RESULT,
          blocks: [{ ...AI_BLOCK, items: [{ ...AI_ROW, positions: [AI_POSITION] }] }],
        };
      if (request.path === AI_CONFIRM) return { ids: ["new"] };
      return defaultHandler()(request);
    }, "/transactions?tab=expense");
    render(<TransactionsPage />, { wrapper });
    const review = await openAiReview();
    await userEvent.click(await review.findByRole("button", { name: "Позиции (1)" }));
    await userEvent.click(review.getByRole("button", { name: "Удалить позицию 1" }));
    await userEvent.click(review.getByRole("button", { name: "Добавить расходы" }));
    await waitFor(() =>
      expect(api.requests.find(({ path }) => path === AI_CONFIRM)?.body).toMatchObject({
        blocks: [{ items: [{ amount: "12", comment: null, positions: [] }] }],
      }),
    );
  });

  it("объединяет суммы и сохраняет порядок позиций при совпадении категорий", async () => {
    let confirmed = false;
    const { api, wrapper } = setup((request) => {
      if (request.path === AI_JOBS) return page(confirmed ? [] : [aiJob("succeeded")]);
      if (request.path === AI_RESULT_PATH)
        return {
          ...AI_RESULT,
          auto_topup_currency: "RUB",
          auto_topup_amount: "900.00",
          blocks: [
            {
              ...AI_BLOCK,
              currency: "USD",
              items: [
                {
                  ...AI_ROW,
                  amount: "4",
                  auto_topup_amount: "300",
                  positions: [{ ...AI_POSITION, amount: "40", source_amount: "40" }],
                },
                {
                  ...AI_ROW,
                  category_id: "c3",
                  amount: "8",
                  auto_topup_amount: "600",
                  positions: [
                    { ...AI_POSITION, name: "Хлеб", amount: "8", source_amount: "8" },
                    { ...AI_POSITION, name: "Хлеб", amount: "8", source_amount: "8" },
                  ],
                },
              ],
            },
          ],
        };
      if (request.path === AI_CONFIRM) {
        confirmed = true;
        return { ids: ["new"] };
      }
      return defaultHandler()(request);
    }, "/transactions?tab=expense");
    render(<TransactionsPage />, { wrapper });
    const review = await openAiReview();
    await review.findByText("Итого эквивалент: 900.00 RUB");
    const equivalents = review.getAllByLabelText("Эквивалент (RUB)");
    fireEvent.change(equivalents[0]!, { target: { value: "400" } });
    expect(review.getByText("Разница по эквиваленту: 100.00 RUB")).toBeInTheDocument();
    expect(review.getByRole("button", { name: "Добавить расходы" })).toBeDisabled();
    fireEvent.change(equivalents[0]!, { target: { value: "300" } });
    await chooseFromDropdown(
      review.getByRole("combobox", { name: "Категория расхода 1" }),
      "Бытовые товары",
    );
    expect(review.getByLabelText("Эквивалент (RUB)")).toHaveValue("900.00");
    expect(review.getByLabelText("Сумма (USD)")).toHaveValue("12.00");
    await userEvent.click(review.getByRole("button", { name: "Добавить расходы" }));
    await waitFor(() =>
      expect(api.requests.find(({ path }) => path === AI_CONFIRM)?.body).toMatchObject({
        blocks: [
          {
            items: [
              {
                category_id: "c3",
                amount: "12.00",
                auto_topup_amount: "900.00",
                comment: null,
                positions: [
                  { name: "Молоко", quantity: "0.35", unit: "кг", amount: "40" },
                  { name: "Хлеб", quantity: "0.35", unit: "кг", amount: "8" },
                  { name: "Хлеб", quantity: "0.35", unit: "кг", amount: "8" },
                ],
              },
            ],
          },
        ],
      }),
    );
  });

  it("показывает отдельные блоки и блокирует подтверждение при отсутствующей дате или неверной сумме блока", async () => {
    const { wrapper } = setup((request) => {
      if (request.path === AI_JOBS) return page([aiJob("succeeded")]);
      if (request.path === AI_RESULT_PATH)
        return {
          ...AI_RESULT,
          wallet_amount: null,
          blocks: [
            AI_BLOCK,
            {
              ...AI_BLOCK,
              id: "block-2",
              currency: "THB",
              receipt_total: "100",
              occurred_at: null,
              needs_wallet_amount: true,
            },
          ],
        };
      return defaultHandler()(request);
    }, "/transactions?tab=expense");
    render(<TransactionsPage />, { wrapper });
    const review = await openAiReview();
    expect(await review.findByText(/Чеки на 100 THB/)).toBeInTheDocument();
    expect(review.getByText(/Чеки на 300000 VND/)).toBeInTheDocument();
    expect(review.getByText("Укажите дату расходов.")).toBeInTheDocument();
    const blockAmount = review.getByLabelText("Сумма списания по блоку (USD)");
    fireEvent.change(blockAmount, { target: { value: "5" } });
    const amounts = review.getAllByLabelText("Сумма (USD)");
    expect(amounts[1]).toHaveValue("");
    expect(review.getByText("Разница по блоку: -5.00 USD")).toBeInTheDocument();
    expect(review.getByRole("button", { name: "Добавить расходы" })).toBeDisabled();
  });

  it("блокирует подтверждение повторяющихся категорий в ответе сервера", async () => {
    const { wrapper } = setup((request) => {
      if (request.path === AI_JOBS) return page([aiJob("succeeded")]);
      if (request.path === AI_RESULT_PATH)
        return {
          ...AI_RESULT,
          blocks: [
            {
              ...AI_BLOCK,
              items: [
                { ...AI_ROW, amount: "6" },
                { ...AI_ROW, amount: "6" },
              ],
            },
          ],
        };
      return defaultHandler()(request);
    }, "/transactions?tab=expense");
    render(<TransactionsPage />, { wrapper });
    const review = await openAiReview();
    expect(
      await review.findByText("Оставьте одну строку на категорию в блоке."),
    ).toBeInTheDocument();
    expect(review.getByRole("button", { name: "Добавить расходы" })).toBeDisabled();
  });

  it("опрашивает список через пять секунд и позволяет удалить активное задание", async () => {
    let statuses = 0;
    let removed = false;
    let showQueued: (value: unknown) => void = () => {};
    const { api, wrapper } = setup((request) => {
      if (request.path === AI_JOBS) {
        if (++statuses === 1)
          return new Promise((resolve) => {
            showQueued = resolve;
          });
        return page(removed ? [] : [aiJob("running")]);
      }
      if (request.path === AI_JOB && request.method === "DELETE") {
        removed = true;
        return undefined;
      }
      return defaultHandler()(request);
    }, "/transactions?tab=expense");
    render(<TransactionsPage />, { wrapper });
    await waitFor(() => expect(requestsTo(api, AI_JOBS)).toHaveLength(1));
    vi.useFakeTimers();
    try {
      await act(async () => {
        showQueued(page([aiJob("queued")]));
        await vi.advanceTimersByTimeAsync(4999);
      });
      expect(screen.getByText("Ожидает в очереди")).toBeInTheDocument();
      expect(requestsTo(api, AI_JOBS)).toHaveLength(1);
      await act(async () => vi.advanceTimersByTimeAsync(2));
      expect(requestsTo(api, AI_JOBS)).toHaveLength(2);
    } finally {
      vi.useRealTimers();
    }
    await userEvent.click(screen.getByRole("button", { name: "Удалить задание" }));
    await userEvent.click(await screen.findByRole("button", { name: "Удалить" }));
    await waitFor(() =>
      expect(screen.queryByRole("button", { name: "Удалить задание" })).not.toBeInTheDocument(),
    );
    expect(api.requests).toContainEqual(
      expect.objectContaining({ method: "DELETE", path: AI_JOB }),
    );
  });
});

describe("инициализация фильтров из URL", () => {
  it("применяет category_ids, wallet_ids и диапазон дат для вкладки expense и предзаполняет окно фильтров", async () => {
    const { api, wrapper } = setup(
      defaultHandler(),
      "/transactions?tab=expense&category_ids=c2,c3&wallet_ids=w1&date_from=2026-12-01&date_to=2026-12-10",
    );
    render(<TransactionsPage />, { wrapper });

    await waitFor(() =>
      expect(requestsTo(api, EXPENSES_PATH)[0]?.query).toMatchObject({
        category_ids: "c2,c3",
        wallet_ids: "w1",
        date_from: "2026-12-01T00:00:00",
        date_to: "2026-12-10T23:59:59",
      }),
    );
    expect(within(operationTabs()).getByRole("radio", { name: "Расход" })).toBeChecked();

    const badge = screen
      .getByRole("button", { name: "Фильтры" })
      .closest(".ant-badge") as HTMLElement;
    expect(await within(badge).findByText("3")).toBeInTheDocument();

    const dialog = await openFilters();
    await userEvent.click(within(dialog).getByRole("combobox", { name: "Кошелёк" }));
    expect(
      await screen.findByText("Наличные", { selector: ".ant-select-item-option-selected *" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByText("Карта", { selector: ".ant-select-item-option-selected *" }),
    ).not.toBeInTheDocument();

    await userEvent.click(within(dialog).getByRole("combobox", { name: "Категория" }));
    expect(
      await screen.findByText("Продукты", { selector: ".ant-select-item-option-selected *" }),
    ).toBeInTheDocument();
    expect(
      await screen.findByText("Бытовые товары", { selector: ".ant-select-item-option-selected *" }),
    ).toBeInTheDocument();
    expect(within(dialog).getByDisplayValue("2026-12-01")).toBeInTheDocument();
    expect(within(dialog).getByDisplayValue("2026-12-10")).toBeInTheDocument();
  });

  it("применяет category_ids для вкладки topup и показывает счётчик на значке", async () => {
    const { api, wrapper } = setup(defaultHandler(), "/transactions?tab=topup&category_ids=c1");
    render(<TransactionsPage />, { wrapper });

    await waitFor(() =>
      expect(requestsTo(api, TOPUPS_PATH)[0]?.query).toMatchObject({
        category_ids: "c1",
      }),
    );
    expect(within(operationTabs()).getByRole("radio", { name: "Пополнение" })).toBeChecked();

    const badge = screen
      .getByRole("button", { name: "Фильтры" })
      .closest(".ant-badge") as HTMLElement;
    expect(await within(badge).findByText("1")).toBeInTheDocument();
  });

  it("пустой category_ids='' интерпретируется как пустой выбор []", async () => {
    const { api, wrapper } = setup(defaultHandler(), "/transactions?tab=expense&category_ids=");
    render(<TransactionsPage />, { wrapper });

    await waitFor(() => expect(requestsTo(api, EXPENSES_PATH)[0]?.query?.category_ids).toBe(""));
    const badge = screen
      .getByRole("button", { name: "Фильтры" })
      .closest(".ant-badge") as HTMLElement;
    expect(await within(badge).findByText("1")).toBeInTheDocument();
  });

  it("очищает устаревшие query-параметры фильтров при сбросе, сохраняя tab", async () => {
    const { api, wrapper } = setup(
      defaultHandler(),
      "/transactions?tab=expense&category_ids=c2&wallet_ids=w1",
    );
    render(<TransactionsPage />, { wrapper });
    await waitFor(() =>
      expect(requestsTo(api, EXPENSES_PATH)[0]?.query).toMatchObject({
        category_ids: "c2",
        wallet_ids: "w1",
      }),
    );

    const dialog = await openFilters();
    await userEvent.click(within(dialog).getByRole("button", { name: "Сбросить" }));
    await waitFor(() => expect(dialog).not.toBeVisible());

    expect(screen.getByTestId("location")).toHaveTextContent("/transactions?tab=expense");
    await waitFor(() => {
      const lastQuery = requestsTo(api, EXPENSES_PATH).at(-1)?.query;
      expect(lastQuery?.category_ids).toBeUndefined();
      expect(lastQuery?.wallet_ids).toBeUndefined();
    });
  });

  it("очищает устаревшие query-параметры фильтров при правке фильтров, сохраняя tab", async () => {
    const { api, wrapper } = setup(
      defaultHandler(),
      "/transactions?tab=expense&category_ids=c2&wallet_ids=w1",
    );
    render(<TransactionsPage />, { wrapper });
    await waitFor(() =>
      expect(requestsTo(api, EXPENSES_PATH)[0]?.query).toMatchObject({
        category_ids: "c2",
        wallet_ids: "w1",
      }),
    );

    const dialog = await openFilters();
    await chooseFromDropdown(within(dialog).getByRole("combobox", { name: "Кошелёк" }), "Карта");
    await userEvent.click(within(dialog).getByRole("button", { name: "Применить" }));
    await waitFor(() => expect(dialog).not.toBeVisible());

    expect(screen.getByTestId("location")).toHaveTextContent("/transactions?tab=expense");
    await waitFor(() =>
      expect(requestsTo(api, EXPENSES_PATH).at(-1)?.query).toMatchObject({
        category_ids: "c2",
        wallet_ids: "w1,w2",
      }),
    );
  });

  it("очищает устаревшие query-параметры фильтров при смене вкладки и сохраняет фильтры вкладки", async () => {
    const { api, wrapper } = setup(
      defaultHandler(),
      "/transactions?tab=expense&category_ids=c2&wallet_ids=w1",
    );
    render(<TransactionsPage />, { wrapper });
    await waitFor(() =>
      expect(requestsTo(api, EXPENSES_PATH)[0]?.query).toMatchObject({
        category_ids: "c2",
        wallet_ids: "w1",
      }),
    );

    await openTab("Пополнение");
    expect(screen.getByTestId("location")).toHaveTextContent("/transactions?tab=topup");
    await waitFor(() => expect(requestsTo(api, TOPUPS_PATH)).not.toHaveLength(0));
    expect(requestsTo(api, TOPUPS_PATH).at(-1)?.query?.category_ids).toBeUndefined();

    await openTab("Расход");
    const badge = screen
      .getByRole("button", { name: "Фильтры" })
      .closest(".ant-badge") as HTMLElement;
    expect(await within(badge).findByText("2")).toBeInTheDocument();
  });

  it("игнорирует некорректные даты в URL без ошибок экрана", async () => {
    const { api, wrapper } = setup(
      defaultHandler(),
      "/transactions?tab=expense&date_from=not-a-date&date_to=2026-12-10",
    );
    render(<TransactionsPage />, { wrapper });

    await waitFor(() => expect(requestsTo(api, EXPENSES_PATH)).not.toHaveLength(0));
    const query = requestsTo(api, EXPENSES_PATH)[0]?.query;
    expect(query?.date_from).toBeUndefined();
    expect(query?.date_to).toBeUndefined();
  });
});

describe("массовое добавление тегов", () => {
  it("добавляет теги выбранным расходам с общими подсказками, валидацией и обновлением списка и словаря тегов", async () => {
    const expenses = [
      ...EXPENSES,
      operation("e2", "c2", [{ currency_id: "cur1", amount: "9.00" }]),
    ];
    const fallback = defaultHandler({ expenses });
    const { api, wrapper } = setup((request) => {
      if (request.path.endsWith("/bulk/tags")) return undefined;
      return fallback(request);
    }, "/transactions?tab=expense");
    render(<TransactionsPage />, { wrapper });

    await userEvent.click(await screen.findByRole("button", { name: "Выбрать операции" }));
    await userEvent.click(screen.getByText("5.00 USD"));
    await userEvent.click(screen.getByText("9.00 USD"));

    await userEvent.click(screen.getByRole("button", { name: "Добавить теги" }));
    const dialog = await screen.findByRole("dialog", { name: "Добавить теги" });
    const submit = within(dialog).getByRole("button", { name: "Добавить" });
    expect(submit).toBeDisabled();

    // Общие подсказки запрашиваются без type
    await waitFor(() =>
      expect(api.requests).toContainEqual(
        expect.objectContaining({
          method: "GET",
          path: `/api/workspaces/${TEST_WORKSPACE_ID}/tags`,
          query: undefined,
        }),
      ),
    );

    const input = within(dialog).getByRole("combobox", { name: "Теги" });
    await userEvent.type(input, "#ошибка");
    fireEvent.keyDown(input, { key: "Enter", code: "Enter", keyCode: 13, which: 13 });
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      "Теги указываются без символа «#»",
    );
    expect(submit).toBeDisabled();

    // Убираем невалидный тег, выбираем подсказку «обмен» и вводим «Кофе »
    await userEvent.click(dialog.querySelector(".ant-tag-close-icon") as HTMLElement);
    await userEvent.click(input);
    const dropdown = await waitFor(() => {
      const match = [
        ...document.querySelectorAll<HTMLElement>(
          ".ant-select-dropdown:not(.ant-select-dropdown-hidden)",
        ),
      ].at(-1);
      if (!match) throw new Error("Выпадающий список подсказок не открыт");
      return match;
    });
    await userEvent.click(
      dropdown.querySelector('.ant-select-item-option[title="обмен"]') as HTMLElement,
    );
    await userEvent.type(input, "Кофе ");
    expect(submit).toBeEnabled();

    const expensesGetsBefore = requestsTo(api, EXPENSES_PATH).length;
    await userEvent.click(submit);

    await waitFor(() =>
      expect(api.requests).toContainEqual(
        expect.objectContaining({
          method: "POST",
          path: `${EXPENSES_PATH}/bulk/tags`,
          body: { ids: ["e1", "e2"], tags: ["обмен", "кофе"] },
        }),
      ),
    );
    await waitFor(() => expect(dialog).not.toBeVisible());
    expect(screen.queryByText(/Выбрано:/)).not.toBeInTheDocument();
    await waitFor(() =>
      expect(requestsTo(api, EXPENSES_PATH).length).toBeGreaterThan(expensesGetsBefore),
    );
  });

  it("добавляет теги выбранным пополнениям через POST /topups/bulk/tags", async () => {
    const fallback = defaultHandler();
    const { api, wrapper } = setup((request) => {
      if (request.path.endsWith("/bulk/tags")) return undefined;
      return fallback(request);
    }, "/transactions?tab=topup");
    render(<TransactionsPage />, { wrapper });

    await userEvent.click(await screen.findByRole("button", { name: "Выбрать операции" }));
    await userEvent.click(screen.getByText("10.00 USD"));
    await userEvent.click(screen.getByRole("button", { name: "Добавить теги" }));

    const dialog = await screen.findByRole("dialog", { name: "Добавить теги" });
    const input = within(dialog).getByRole("combobox", { name: "Теги" });
    await userEvent.type(input, "премия ");
    await userEvent.click(within(dialog).getByRole("button", { name: "Добавить" }));

    await waitFor(() =>
      expect(api.requests).toContainEqual(
        expect.objectContaining({
          method: "POST",
          path: `${TOPUPS_PATH}/bulk/tags`,
          body: { ids: ["p1"], tags: ["премия"] },
        }),
      ),
    );
  });
});

describe("фильтрация по тегам и URL-параметры тегов", () => {
  it.each([
    {
      tab: "expense",
      path: EXPENSES_PATH,
      categoryId: "c2",
      categoryName: "Продукты",
      tag: "поездка",
    },
    { tab: "topup", path: TOPUPS_PATH, categoryId: "c1", categoryName: "Зарплата", tag: "обмен" },
  ])(
    "снимает ограничения кошелька, категории и тегов на вкладке $tab",
    async ({ tab, path, categoryId, categoryName, tag }) => {
      const { api, wrapper } = setup(
        defaultHandler(),
        `/transactions?tab=${tab}&wallet_ids=w1&category_ids=${categoryId}&tags=${tag}&untagged=true&date_from=2026-03-01&date_to=2026-03-10`,
      );
      render(<TransactionsPage />, { wrapper });
      await waitFor(() =>
        expect(requestsTo(api, path).at(-1)?.query).toMatchObject({
          wallet_ids: "w1",
          category_ids: categoryId,
          tags: tag,
          untagged: true,
        }),
      );
      const badge = screen
        .getByRole("button", { name: "Фильтры" })
        .closest(".ant-badge") as HTMLElement;
      expect(within(badge).getByText("4")).toBeInTheDocument();
      const before = requestsTo(api, path).length;
      const dialog = await openFilters();
      await chooseFromDropdown(
        within(dialog).getByRole("combobox", { name: "Кошелёк" }),
        "Наличные",
      );
      await chooseFromDropdown(
        within(dialog).getByRole("combobox", { name: "Категория" }),
        categoryName,
      );
      await chooseFromDropdown(within(dialog).getByRole("combobox", { name: "Теги" }), tag);
      await chooseFromDropdown(within(dialog).getByRole("combobox", { name: "Теги" }), "Без тега");
      expect(requestsTo(api, path)).toHaveLength(before);
      expect(within(badge).getByText("4")).toBeInTheDocument();
      await userEvent.click(within(dialog).getByRole("button", { name: "Применить" }));
      await waitFor(() => {
        const query = requestsTo(api, path).at(-1)?.query;
        expect(query).toMatchObject({
          offset: 0,
          date_from: expect.any(String),
          date_to: expect.any(String),
        });
        expect(query?.wallet_ids).toBeUndefined();
        expect(query?.category_ids).toBeUndefined();
        expect(query).not.toHaveProperty("tags");
        expect(query).not.toHaveProperty("untagged");
      });
      expect(within(badge).getByText("1")).toBeInTheDocument();
      await waitFor(() => expect(dialog).not.toBeVisible());
      const reopened = await openFilters();
      for (const label of ["Кошелёк", "Категория", "Теги"]) {
        const input = within(reopened).getByRole("combobox", { name: label });
        expect(
          input.closest(".ant-select")?.querySelectorAll(".ant-select-selection-item"),
        ).toHaveLength(0);
      }
    },
  );

  it("сохраняет старые явные пустые URL-фильтры при закрытии и изменении соседнего поля", async () => {
    const { api, wrapper } = setup(
      defaultHandler(),
      "/transactions?tab=expense&wallet_ids=&category_ids=&tags=",
    );
    render(<TransactionsPage />, { wrapper });
    await waitFor(() =>
      expect(requestsTo(api, EXPENSES_PATH).at(-1)?.query).toMatchObject({
        wallet_ids: "",
        category_ids: "",
        tags: "",
      }),
    );
    const before = requestsTo(api, EXPENSES_PATH).length;
    let dialog = await openFilters();
    await userEvent.click(within(dialog).getByRole("button", { name: /Close|Закрыть/ }));
    await waitFor(() => expect(dialog).not.toBeVisible());
    expect(requestsTo(api, EXPENSES_PATH)).toHaveLength(before);
    dialog = await openFilters();
    await chooseFromDropdown(within(dialog).getByRole("combobox", { name: "Кошелёк" }), "Наличные");
    await userEvent.click(within(dialog).getByRole("button", { name: "Применить" }));
    await waitFor(() =>
      expect(requestsTo(api, EXPENSES_PATH).at(-1)?.query).toMatchObject({
        wallet_ids: "w1",
        category_ids: "",
        tags: "",
      }),
    );
  });

  it("применяет типизированный фильтр тегов с «Без тега», обновляет Badge и изолирует вкладки", async () => {
    const { api, wrapper } = setup(defaultHandler(), "/transactions?tab=expense");
    render(<TransactionsPage />, { wrapper });
    await waitFor(() => expect(requestsTo(api, EXPENSES_PATH)).not.toHaveLength(0));

    const dialog = await openFilters();
    const combobox = within(dialog).getByRole("combobox", { name: "Теги" });
    await userEvent.click(combobox);
    const dropdown = await waitFor(() => {
      const match = [
        ...document.querySelectorAll<HTMLElement>(
          ".ant-select-dropdown:not(.ant-select-dropdown-hidden)",
        ),
      ].at(-1);
      if (!match) throw new Error("Выпадающий список тегов не открыт");
      return match;
    });
    await waitFor(() => expect(within(dropdown).getByText("поездка")).toBeInTheDocument());
    expect(within(dropdown).queryByText("обмен")).not.toBeInTheDocument();

    await userEvent.click(within(dropdown).getByText("поездка"));
    await userEvent.click(within(dropdown).getByText("Без тега"));
    await userEvent.click(within(dialog).getByRole("button", { name: "Применить" }));
    await waitFor(() => expect(dialog).not.toBeVisible());

    await waitFor(() =>
      expect(requestsTo(api, EXPENSES_PATH).at(-1)?.query).toMatchObject({
        tags: "поездка",
        untagged: true,
        offset: 0,
      }),
    );

    const badge = screen
      .getByRole("button", { name: "Фильтры" })
      .closest(".ant-badge") as HTMLElement;
    expect(await within(badge).findByText("1")).toBeInTheDocument();

    // На вкладке «Пополнение» фильтр тегов не задан
    await openTab("Пополнение");
    await waitFor(() => expect(requestsTo(api, TOPUPS_PATH)).not.toHaveLength(0));
    expect(requestsTo(api, TOPUPS_PATH).at(-1)?.query?.tags).toBeUndefined();
    expect(requestsTo(api, TOPUPS_PATH).at(-1)?.query?.untagged).toBeUndefined();
  });

  it("инициализирует tags и untagged из URL и очищает их при сбросе фильтров (replace: true)", async () => {
    const { api, wrapper } = setup(
      defaultHandler(),
      "/transactions?tab=expense&tags=поездка&untagged=true",
    );
    render(<TransactionsPage />, { wrapper });

    await waitFor(() =>
      expect(requestsTo(api, EXPENSES_PATH)[0]?.query).toMatchObject({
        tags: "поездка",
        untagged: true,
      }),
    );

    const badge = screen
      .getByRole("button", { name: "Фильтры" })
      .closest(".ant-badge") as HTMLElement;
    expect(await within(badge).findByText("1")).toBeInTheDocument();

    const dialog = await openFilters();
    await userEvent.click(within(dialog).getByRole("button", { name: "Сбросить" }));
    await waitFor(() => expect(dialog).not.toBeVisible());

    expect(screen.getByTestId("location")).toHaveTextContent("/transactions?tab=expense");
    await waitFor(() => {
      const last = requestsTo(api, EXPENSES_PATH).at(-1)?.query;
      expect(last?.tags).toBeUndefined();
      expect(last?.untagged).toBeUndefined();
    });
  });

  it("пустой tags='' в URL интерпретируется как пустой выбор", async () => {
    const { api, wrapper } = setup(defaultHandler(), "/transactions?tab=expense&tags=");
    render(<TransactionsPage />, { wrapper });

    await waitFor(() => expect(requestsTo(api, EXPENSES_PATH)[0]?.query?.tags).toBe(""));
    expect(requestsTo(api, EXPENSES_PATH)[0]?.query?.untagged).toBeUndefined();
  });
});

const QR_VALIDATE = `${EXPENSES_PATH}/ai/qr/validate`;
const QR_PREVIEW = `${EXPENSES_PATH}/ai/qr/preview`;
const QR_RETRY = `${AI_JOB}/retry`;
const QR_RAW = "t=20260301T0012&s=120.00&fn=1234567890123456&i=001&fp=002&n=1";
const QR_RECEIPT = {
  receipt_at: "2026-03-01T00:12:00",
  receipt_total: "120.00",
  currency: "RUB",
  fn: "1234567890123456",
  i: "001",
  fp: "002",
  n: 1,
};

async function openQrScanner() {
  await userEvent.click(await screen.findByRole("button", { name: AI_BUTTON }));
  expect(screen.queryByRole("menuitem", { name: "AI чек" })).not.toBeInTheDocument();
  await userEvent.click(await screen.findByRole("menuitem", { name: "QR (Россия)" }));
  return within(await screen.findByRole("dialog", { name: "Сканировать QR (Россия)" }));
}

describe("Импорт чека QR (Россия)", () => {
  it("отдельно проверяет строку и запускает импорт с тем же ключом после сетевой ошибки", async () => {
    let attempts = 0;
    const { api, toast, wrapper } = setup((request) => {
      if (request.path === AI_CAPABILITY) return { enabled: false, qr_enabled: true };
      if (request.path === QR_VALIDATE) return QR_RECEIPT;
      if (request.path === QR_PREVIEW) {
        if (++attempts === 1) throw new ApiError({ kind: "network", status: null });
        return { job_id: "job-1" };
      }
      return defaultHandler()(request);
    }, "/transactions?tab=expense");
    render(<TransactionsPage />, { wrapper });
    await openQrScanner();
    await act(async () => {
      camera.read?.(QR_RAW);
      camera.read?.(QR_RAW);
    });
    const form = within(await screen.findByRole("dialog", { name: "Импорт чека QR (Россия)" }));
    const validations = api.requests.filter(({ path }) => path === QR_VALIDATE);
    expect(validations).toHaveLength(1);
    expect(validations[0]?.method).toBe("POST");
    expect(validations[0]?.body).toEqual({ qrraw: QR_RAW });
    expect(form.getByText(/01\.03\.2026 00:12:00/)).toBeInTheDocument();
    expect(form.getByText(/120\.00 RUB/)).toBeInTheDocument();
    const wallet = form.getByRole("combobox", { name: "Кошелёк" });
    await chooseFromDropdown(wallet, "Карта (RUB)");
    expect(form.queryByLabelText(/^Сумма списания/)).not.toBeInTheDocument();
    await chooseFromDropdown(wallet, "Наличные (USD)");
    const submit = form.getByRole("button", { name: "Импортировать чек" });
    expect(submit).toBeDisabled();
    await userEvent.type(form.getByLabelText("Сумма списания (USD)"), "11.75");
    await chooseFromDropdown(wallet, "Карта (RUB)");
    await chooseFromDropdown(wallet, "Наличные (USD)");
    const amount = form.getByLabelText("Сумма списания (USD)");
    expect(amount).toHaveValue("");
    await userEvent.type(amount, "12.50");
    await chooseFromDropdown(
      form.getByRole("combobox", { name: "Категории для распознавания" }),
      "Продукты",
    );
    await userEvent.type(form.getByLabelText("Комментарий для ИИ"), "  чай к продуктам  ");
    await userEvent.click(submit);
    await waitFor(() => expect(toast.error).toHaveBeenCalledTimes(1));
    await userEvent.click(await form.findByRole("button", { name: "Повторить отправку" }));
    expect(await screen.findByText("QR-задание добавлено")).toBeInTheDocument();
    const submissions = api.requests.filter(({ path }) => path === QR_PREVIEW);
    expect(submissions).toHaveLength(2);
    expect(submissions[0]?.body).toEqual({
      qrraw: QR_RAW,
      wallet_id: "w1",
      category_ids: ["c2"],
      wallet_amount: "12.50",
      comment: "чай к продуктам",
    });
    expect(submissions[0]?.headers?.["Idempotency-Key"]).toMatch(/^[\da-f-]{36}$/);
    expect(submissions[1]).toEqual(submissions[0]);
  }, 15000);

  it("опускает сумму и категории при выборе RUB и всех расходов", async () => {
    const { api, wrapper } = setup((request) => {
      if (request.path === AI_CAPABILITY) return { enabled: false, qr_enabled: true };
      if (request.path === QR_VALIDATE) return QR_RECEIPT;
      if (request.path === QR_PREVIEW) return { job_id: "job-1" };
      return defaultHandler()(request);
    }, "/transactions?tab=expense");
    render(<TransactionsPage />, { wrapper });
    await openQrScanner();
    await act(async () => camera.read?.(QR_RAW));
    const form = within(await screen.findByRole("dialog", { name: "Импорт чека QR (Россия)" }));
    await chooseFromDropdown(form.getByRole("combobox", { name: "Кошелёк" }), "Карта (RUB)");
    await userEvent.click(form.getByRole("button", { name: "Импортировать чек" }));
    await waitFor(() =>
      expect(api.requests.find(({ path }) => path === QR_PREVIEW)?.body).toEqual({
        qrraw: QR_RAW,
        wallet_id: "w2",
      }),
    );
  });

  it("показывает ошибку QR и отменяет следующую проверку при выходе из сканера", async () => {
    let attempts = 0;
    let finishValidation: (value: unknown) => void = () => {};
    const { api, toast, wrapper } = setup((request) => {
      if (request.path === AI_CAPABILITY) return { enabled: false, qr_enabled: true };
      if (request.path === QR_VALIDATE) {
        if (++attempts === 1) throw new ApiError({ kind: "validation", status: 400 });
        return new Promise((resolve) => {
          finishValidation = resolve;
        });
      }
      return defaultHandler()(request);
    }, "/transactions?tab=expense");
    render(<TransactionsPage />, { wrapper });
    const scanner = await openQrScanner();
    await act(async () => camera.read?.("отклонённый QR"));
    expect(
      await scanner.findByText("QR-код российского чека прихода некорректен."),
    ).toBeInTheDocument();
    expect(toast.error).not.toHaveBeenCalled();
    await userEvent.click(scanner.getByRole("button", { name: "Сканировать снова" }));
    await act(async () => camera.read?.(QR_RAW));
    const request = api.requests.filter(({ path }) => path === QR_VALIDATE)[1];
    expect(request?.signal?.aborted).toBe(false);
    await userEvent.click(scanner.getByRole("button", { name: "Отмена" }));
    expect(request?.signal?.aborted).toBe(true);
    await act(async () => finishValidation(QR_RECEIPT));
    expect(
      screen.queryByRole("dialog", { name: "Импорт чека QR (Россия)" }),
    ).not.toBeInTheDocument();
    expect(api.requests.filter(({ path }) => path === QR_PREVIEW)).toHaveLength(0);
  });

  it.each([
    { name: "только QR", types: ["qr"], labels: ["QR (Россия)"] },
    { name: "только фото", types: ["photo"], labels: ["Фото"] },
    { name: "QR и фото", types: ["qr", "photo"], labels: ["QR (Россия)", "Фото"] },
  ])("подписывает задания в блоке «AI чек»: $name", async ({ types, labels }) => {
    const { wrapper } = setup((request) => {
      if (request.path === AI_JOBS)
        return page(
          types.map((job_type) => ({
            ...aiJob(job_type === "qr" ? "succeeded" : "failed"),
            job_id: job_type,
            job_type,
          })),
        );
      return defaultHandler()(request);
    }, "/transactions?tab=expense");
    render(<TransactionsPage />, { wrapper });
    const title = await screen.findByText("AI чек");
    const block = within(title.closest(".ant-card") as HTMLElement);
    const shown = block.getAllByText(/^(QR \(Россия\)|Фото)$/);
    expect(shown.map((label) => label.textContent)).toEqual(labels);
    for (const label of shown) {
      const status = label.textContent === "Фото" ? "Ошибка распознавания" : "Готово к проверке";
      expect(label.closest(".ant-flex")).toContainElement(block.getByText(status));
    }
  });

  it("показывает причины сбоев фото и QR и разрешает повтор по контракту", async () => {
    const failures = [
      [
        "photo",
        "no_prices",
        "На фото не найдены цены. Переснимите чек или загрузите другое фото",
        false,
      ],
      [
        "photo",
        "no_receipt",
        "На фото не найден чек. Переснимите чек или загрузите другое фото",
        false,
      ],
      ["photo", "interrupted", "Обработка прервана. Повторите отправку фото", false],
      ["qr", "interrupted", "Обработка прервана. Повторите QR-задание", true],
      [
        "qr",
        "invalid_response",
        "Модель вернула неполный или недопустимый ответ. Повторите позже",
        true,
      ],
      ["qr", "provider_error", "Сервис распознавания временно недоступен. Повторите позже", true],
      ["qr", "qr_invalid", "Фискальные данные чека некорректны или расходятся с QR", false],
      ["qr", "qr_rate_limit", "Сервис проверки чеков достиг лимита. Повторите позже", true],
      ["qr", "unavailable", "Сервис обработки временно недоступен. Повторите позже", true],
      ["qr", "timeout", "Сервис не ответил вовремя. Повторите позже", true],
      ["qr", "constructor", "Сбой распознавания. Повторите позже", false],
    ] as const;
    const { wrapper } = setup((request) => {
      if (request.path === AI_JOBS)
        return page(
          failures.map(([job_type, error_code]) => ({
            ...aiJob("failed"),
            job_id: `${job_type}-${error_code}`,
            job_type,
            error_code,
          })),
        );
      return defaultHandler()(request);
    }, "/transactions?tab=expense");
    render(<TransactionsPage />, { wrapper });
    await screen.findByText("AI чек");
    for (const [, , message, retryable] of failures) {
      const details = screen.getByText(message).closest(".ant-flex");
      expect(details).toBeInTheDocument();
      const retry = within(details!.parentElement!).queryByRole("button", { name: "Повторить" });
      expect(Boolean(retry)).toBe(retryable);
    }
  });

  it.each(["invalid_response", "provider_error"])(
    "повторяет QR-задание со сбоем %s",
    async (code) => {
      let retried = false;
      const { api, wrapper } = setup((request) => {
        if (request.path === AI_JOBS)
          return page([
            {
              ...aiJob(retried ? "queued" : "failed"),
              job_type: "qr",
              error_code: retried ? null : code,
            },
          ]);
        if (request.path === QR_RETRY) {
          retried = true;
          return { job_id: "job-1" };
        }
        return defaultHandler()(request);
      }, "/transactions?tab=expense");
      render(<TransactionsPage />, { wrapper });
      await userEvent.click(await screen.findByRole("button", { name: "Повторить" }));
      expect(await screen.findByText("Ожидает в очереди")).toBeInTheDocument();
      expect(api.requests.filter(({ path }) => path === QR_RETRY)).toMatchObject([
        { method: "POST", body: undefined },
      ]);
    },
  );

  it("повторяет только временную ошибку QR и открывает готовое задание для проверки", async () => {
    let status = "failed";
    let resolveRefinement: (value: unknown) => void = () => {};
    const { api, wrapper } = setup((request) => {
      if (request.path === AI_JOB)
        return new Promise((resolve) => {
          resolveRefinement = resolve;
        });
      if (request.path === `${AI_JOB}/refine`) return { job_id: "job-1" };
      if (request.path === AI_JOBS)
        return page([
          {
            ...aiJob(status),
            job_type: "qr",
            error_code: status === "failed" ? "qr_pending" : null,
          },
          { ...aiJob("failed"), job_id: "rejected", job_type: "qr", error_code: "qr_rejected" },
          { ...aiJob("failed"), job_id: "photo", error_code: "timeout" },
        ]);
      if (request.path === QR_RETRY) {
        status = "queued";
        return { job_id: "job-1" };
      }
      if (request.path === AI_RESULT_PATH)
        return {
          ...AI_RESULT,
          blocks: [
            {
              ...AI_BLOCK,
              currency: "RUB",
              receipt_total: "120.00",
              items: [
                {
                  ...AI_ROW,
                  positions: [
                    { ...AI_POSITION, amount: null, source_amount: "120.00", quantity_hint: null },
                  ],
                },
              ],
            },
          ],
        };
      if (request.path === AI_CONFIRM) return { ids: ["new"] };
      return defaultHandler()(request);
    }, "/transactions?tab=expense");
    render(<TransactionsPage />, { wrapper });
    expect(await screen.findAllByText("QR (Россия)")).toHaveLength(2);
    expect(screen.getByText("Данные чека ещё не готовы. Повторите позже")).toBeInTheDocument();
    expect(screen.getByText("Сервис проверки отклонил чек")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Повторить" }));
    expect(await screen.findByText("Ожидает в очереди")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Повторить" })).not.toBeInTheDocument();
    expect(api.requests.find(({ path }) => path === QR_RETRY)).toMatchObject({
      method: "POST",
      body: undefined,
    });
    status = "running";
    await screen.findByText("Обрабатываем чек", undefined, { timeout: 7000 });
    expect(screen.queryByRole("button", { name: "Повторить" })).not.toBeInTheDocument();
    status = "succeeded";
    await screen.findByText("Готово к проверке", undefined, { timeout: 7000 });
    const review = await openAiReview();
    await userEvent.click(await review.findByRole("button", { name: "Позиции (1)" }));
    expect(review.getByText("Исходная сумма 120 RUB")).toBeInTheDocument();
    await chooseFromDropdown(
      review.getByRole("combobox", { name: "Категория расхода 1" }),
      "Бытовые товары",
    );
    fireEvent.change(review.getByLabelText("Количество"), { target: { value: "2" } });
    await chooseFromDropdown(
      review.getByRole("combobox", { name: "Единица измерения" }),
      "шт — Штука",
    );
    fireEvent.change(review.getByLabelText("Сумма позиции (USD)"), { target: { value: "12" } });
    fireEvent.change(review.getByLabelText("Что исправить"), {
      target: { value: "Уточни единицу" },
    });
    await userEvent.click(review.getByRole("button", { name: "Доработать" }));
    await userEvent.click(await screen.findByRole("button", { name: "Доработать и заменить" }));
    await waitFor(() => expect(requestsTo(api, AI_JOB)).toHaveLength(1));
    await act(async () =>
      resolveRefinement({
        ...aiJob("succeeded"),
        job_type: "qr",
        refine_error_code: "unavailable",
      }),
    );
    expect(
      await screen.findByText(
        "Не удалось доработать результат. Повторите отправку замечания позже. Показан предыдущий вариант.",
      ),
    ).toBeInTheDocument();
    await userEvent.click(await review.findByRole("button", { name: "Позиции (1)" }));
    expect(review.getByLabelText("Количество")).toHaveValue("2");
    expect(review.getByLabelText("Сумма позиции (USD)")).toHaveValue("12");
    fireEvent.change(review.getByLabelText("Что исправить"), {
      target: { value: "Уточни количество" },
    });
    expect(review.getByRole("button", { name: "Доработать" })).toBeEnabled();
    await userEvent.click(review.getByRole("button", { name: "Добавить расходы" }));
    await waitFor(() =>
      expect(api.requests.find(({ path }) => path === AI_CONFIRM)?.body).toMatchObject({
        blocks: [
          {
            items: [
              { category_id: "c3", positions: [{ amount: "12", quantity: "2", unit: "шт" }] },
            ],
          },
        ],
      }),
    );
  }, 23000);
});
