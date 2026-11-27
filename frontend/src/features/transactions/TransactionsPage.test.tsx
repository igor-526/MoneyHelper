import { QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import dayjs from "dayjs";
import type { ReactNode } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { WorkspaceContext } from "@/features/workspaces/WorkspaceContext";
import { ApiError, ApiClientProvider } from "@/shared/api";
import { createQueryClient } from "@/shared/errors";
import { ToastProvider } from "@/shared/ui";
import { type FakeHandler, FakeApiClient } from "@/test/FakeApiClient";
import { createToastSpy } from "@/test/toastSpy";
import { DEFAULT_PAGE_SIZE } from "./useTransactions";
import { TransactionsPage } from "./TransactionsPage";

const TEST_WORKSPACE_ID = "workspace-1";

const WALLETS = [
  {
    id: "w1",
    name: "Наличные",
    icon: "wallet",
    currency_id: "cur1",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: null,
  },
  {
    id: "w2",
    name: "Карта",
    icon: "credit-card",
    currency_id: "cur2",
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
    icon: "banknote",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: null,
  },
  {
    id: "c2",
    type: "expense",
    name: "Продукты",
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
    comment: null,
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
  return (request) => {
    if (request.path === TOPUPS_PATH) return page(overrides.topups ?? TOPUPS, overrides);
    if (request.path === EXPENSES_PATH) return page(overrides.expenses ?? EXPENSES, overrides);
    return page([]);
  };
}

function withFixtures(handler: FakeHandler): FakeHandler {
  return (request) => {
    if (request.path === "/api/workspaces") return page([WORKSPACE], { limit: 100 });
    if (request.path === `/api/workspaces/${TEST_WORKSPACE_ID}/wallets`)
      return page(WALLETS, { limit: 100 });
    if (request.path === "/api/currencies") return page(CURRENCIES, { limit: 100 });
    if (request.path === `/api/workspaces/${TEST_WORKSPACE_ID}/categories`) {
      const type = request.query?.type as string | undefined;
      const items = type ? CATEGORIES.filter((c) => c.type === type) : CATEGORIES;
      return page(items, { limit: 100 });
    }
    if (request.path.endsWith("/rates")) {
      return { workspace_currency_id: "cur1", wallet_currency_id: "cur1", rate: "1" };
    }
    return handler(request);
  };
}

function setup(handler: FakeHandler, path = "/transactions?tab=topup") {
  const api = new FakeApiClient(withFixtures(handler));
  const toast = createToastSpy();
  const client = createQueryClient(toast);
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>
      <ApiClientProvider client={api}>
        <WorkspaceContext.Provider value={TEST_WORKSPACE_ID}>
          <ToastProvider>
            <MemoryRouter initialEntries={[path]}>
              <Routes>
                <Route path="/transactions" element={children} />
              </Routes>
            </MemoryRouter>
          </ToastProvider>
        </WorkspaceContext.Provider>
      </ApiClientProvider>
    </QueryClientProvider>
  );
  return { api, toast, wrapper };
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
    "Выбрать всё",
  );
  await chooseFromDropdown(
    within(dialog).getByRole("combobox", { name: comboboxName }),
    optionLabel,
  );
  await userEvent.click(within(dialog).getByRole("button", { name: "Применить" }));
  await waitFor(() => expect(dialog).not.toBeVisible());
}

function activePanel(): HTMLElement {
  return document.querySelector<HTMLElement>('[role="tabpanel"][aria-hidden="false"]')!;
}

/** Поле формы (без `aria-label`) — combobox ищется по подписи `Form.Item`. */
async function fillFormOption(labelText: string, optionLabel: string) {
  const dialog = screen.getByRole("dialog");
  const label = within(dialog).getByText(labelText);
  const formItem = label.closest(".ant-form-item") as HTMLElement;
  await chooseFromDropdown(within(formItem).getByRole("combobox"), optionLabel);
}

async function openTab(name: "Пополнение" | "Расход") {
  await userEvent.click(screen.getByRole("tab", { name }));
}

async function goToPage(pageNumber: number) {
  await userEvent.click(within(activePanel()).getByRole("button", { name: String(pageNumber) }));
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
    expect(screen.getByRole("tab", { name: "Расход" })).toHaveAttribute("aria-selected", "true");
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
    await chooseFromDropdown(
      within(dialog).getByRole("combobox", { name: "Кошелёк" }),
      "Выбрать всё",
    );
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
    await chooseFromDropdown(
      within(dialog).getByRole("combobox", { name: "Кошелёк" }),
      "Выбрать всё",
    );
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
    expect(screen.getAllByRole("tab").map((tab) => tab.textContent)).toEqual([
      "Расход",
      "Пополнение",
    ]);
  });

  it("устаревший tab=transfer открывает расход", async () => {
    const { wrapper } = setup(defaultHandler(), "/transactions?tab=transfer");
    render(<TransactionsPage />, { wrapper });

    expect(await screen.findByText("Продукты")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Расход" })).toHaveAttribute("aria-selected", "true");
  });

  it("пустая вкладка «Пополнение» показывает EmptyState, действие открывает форму пополнения", async () => {
    const { wrapper } = setup(defaultHandler({ topups: [] }));
    render(<TransactionsPage />, { wrapper });

    expect(await screen.findByText("Пополнений пока нет")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Создать пополнение" }));

    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("Создать пополнение")).toBeInTheDocument();
  });

  it("пустая вкладка «Расход» показывает EmptyState, действие открывает форму расхода", async () => {
    const { wrapper } = setup(defaultHandler({ expenses: [] }), "/transactions?tab=expense");
    render(<TransactionsPage />, { wrapper });

    expect(await screen.findByText("Расходов пока нет")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Создать расход" }));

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
      "Выбрать всё",
    );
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

    await userEvent.click(screen.getByRole("button", { name: "Создать пополнение" }));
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

    await userEvent.click(screen.getByRole("button", { name: "Создать расход" }));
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

    await userEvent.click(screen.getByRole("button", { name: "Создать пополнение" }));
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
  expect(screen.getByRole("tab", { name: "Расход" })).toHaveAttribute("aria-selected", "true");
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
  const remove = screen.getByRole("button", { name: "Удалить" });
  const cancel = screen.getByRole("button", { name: "Отменить выбор" });
  expect(move).toHaveTextContent(/^$/);
  expect(remove).toHaveTextContent(/^$/);
  expect(cancel).toHaveTextContent(/^$/);
  expect(move).toBeDisabled();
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
