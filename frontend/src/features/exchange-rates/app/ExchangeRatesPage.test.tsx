import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { FakeApiClient } from "@/test/FakeApiClient";
import { renderApp } from "@/test/renderApp";
import { DEFAULT_WORKSPACE, withSession } from "@/test/session";

const ROOT = `/api/workspaces/${DEFAULT_WORKSPACE.id}`;
const WORKSPACE_CURRENCY = { id: DEFAULT_WORKSPACE.currency_id, code: "RUB" };
const CURRENCIES = [
  { id: DEFAULT_WORKSPACE.currency_id, code: "RUB", name: "Рубль", decimal_places: 2 },
  { id: "cny", code: "CNY", name: "Юань", decimal_places: 2 },
  { id: "vnd", code: "VND", name: "Донг", decimal_places: 0 },
  { id: "usd", code: "USD", name: "Доллар США", decimal_places: 2 },
  { id: "jpy", code: "JPY", name: "Иена", decimal_places: 0 },
];
const SOURCES = [
  {
    currency: { id: "cny", code: "CNY" },
    wallets: [
      {
        id: "card",
        name: "Карта",
        rate: { wallet_amount: "3", workspace_amount: "1" },
        fixed_rates: [
          { target_currency: { id: "vnd", code: "VND" }, rate: "3.0000000000" },
          { target_currency: { id: "jpy", code: "JPY" }, rate: "2.5000000000" },
        ],
      },
      {
        id: "second",
        name: "Вторая карта",
        fixed_rates: [],
        rate: { wallet_amount: "1", workspace_amount: "2" },
      },
      {
        id: "empty",
        name: "Без пополнений",
        rate: null,
        fixed_rates: [{ target_currency: { id: "vnd", code: "VND" }, rate: "1" }],
      },
    ],
  },
  {
    currency: { id: "vnd", code: "VND" },
    wallets: [
      {
        id: "real-vnd",
        name: "Наличные VND",
        fixed_rates: [],
        rate: { wallet_amount: "1", workspace_amount: "2" },
      },
    ],
  },
  {
    currency: { id: "usd", code: "USD" },
    wallets: [
      {
        id: "cash",
        name: "Наличные",
        fixed_rates: [],
        rate: { wallet_amount: "1", workspace_amount: "2" },
      },
    ],
  },
];

function page<T>(items: T[]) {
  return { items, total: items.length, limit: 20, offset: 0 };
}

function setup(currencies = SOURCES, path = "/exchange-rates") {
  const api = new FakeApiClient(
    withSession(({ path: requestPath, query }) => {
      if (requestPath === `${ROOT}/exchange-rates`) {
        return { workspace_currency: WORKSPACE_CURRENCY, currencies };
      }
      if (requestPath === "/api/currencies") return page(CURRENCIES);
      if (requestPath === `${ROOT}/wallets`) return page([]);
      if (requestPath === `${ROOT}/fixed-rates`) return page([]);
      if (requestPath === `${ROOT}/tags`) return { items: ["обмен"] };
      if (requestPath === `${ROOT}/analytics/rates`) {
        return {
          base_currency_id: query?.currency_id,
          quote_currency_id: WORKSPACE_CURRENCY.id,
          points: [],
          wallet_points: {},
        };
      }
      throw new Error(`Неожиданный запрос ${requestPath}`);
    }),
  );
  const { router } = renderApp({ apiClient: api, path });
  return { user: userEvent.setup(), api, router };
}

async function select(user: ReturnType<typeof userEvent.setup>, label: string, option: string) {
  await user.click(await screen.findByRole("combobox", { name: label }));
  const dropdown = await waitFor(() => {
    const match = [
      ...document.querySelectorAll<HTMLElement>(
        ".ant-select-dropdown:not(.ant-select-dropdown-hidden, .ant-slide-up-leave)",
      ),
    ].at(-1);
    if (!match) throw new Error("Выпадающий список ещё не отрисован");
    return match;
  });
  await user.click(within(dropdown).getByText(option, { exact: true }));
}

describe("раздел «Курс»", () => {
  it("показывает три вкладки на PageTabs без ссылки «Ручные курсы» и синхронизирует ?tab=", async () => {
    const { user, router } = setup();
    expect(await screen.findByRole("heading", { name: "Курс" })).toBeInTheDocument();

    const tabs = screen.getByRole("radiogroup", { name: "Раздел курса" });
    expect(within(tabs).getAllByRole("radio")).toHaveLength(3);
    expect(within(tabs).getByRole("radio", { name: "Калькулятор" })).toBeChecked();
    expect(screen.queryByRole("link", { name: "Ручные курсы" })).not.toBeInTheDocument();

    await user.click(within(tabs).getByText("Курс"));
    expect(router.state.location.search).toBe("?tab=rate");
    expect(await screen.findByText("Весь период")).toBeInTheDocument();

    await user.click(within(tabs).getByText("Ручные курсы"));
    expect(router.state.location.search).toBe("?tab=fixed-rates");
    expect(await screen.findByRole("button", { name: "Добавить курс" })).toBeInTheDocument();
  });

  it("открывает нужную вкладку по ?tab= и сбрасывает неизвестное значение на «Калькулятор»", async () => {
    setup(SOURCES, "/exchange-rates?tab=rate");
    expect(await screen.findByText("Весь период")).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Курс" })).toBeChecked();
  });

  it("неизвестное значение ?tab= открывает «Калькулятор»", async () => {
    setup(SOURCES, "/exchange-rates?tab=unknown");
    expect(await screen.findByRole("combobox", { name: "Валюта" })).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Калькулятор" })).toBeChecked();
  });

  it("запрашивает курсы и пересчитывает суммы в обе стороны", async () => {
    const { user, api } = setup();
    expect(await screen.findByRole("heading", { name: "Курс" })).toBeInTheDocument();
    await select(user, "Валюта", "CNY");
    await select(user, "Источник курса", "Карта");

    const cny = screen.getByRole("textbox", { name: "Сумма в CNY" });
    const rub = screen.getByRole("textbox", { name: "Сумма в RUB" });
    expect(cny).toHaveValue("1");
    expect(rub).toHaveValue("0.33333");
    await user.clear(cny);
    expect(rub).toHaveValue("");
    await user.type(cny, "3,000000");
    expect(cny).toHaveValue("3,000000");
    expect(rub).toHaveValue("1");
    await user.clear(rub);
    expect(cny).toHaveValue("");
    await user.type(rub, "2.5");
    expect(cny).toHaveValue("7.5");

    expect(api.requests.filter(({ path }) => path.endsWith("/exchange-rates"))).toHaveLength(1);
  });

  it("предлагает пополнить кошелёк без курса и сбрасывает источник при смене валюты", async () => {
    const { user } = setup();
    await select(user, "Валюта", "CNY");
    await select(user, "Источник курса", "Без пополнений");
    expect(screen.getByText(/Добавьте хотя бы одно пополнение/)).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Сумма в CNY" })).toHaveValue("1");
    expect(screen.getByRole("textbox", { name: "Сумма в RUB" })).toBeDisabled();
    expect(screen.getByRole("textbox", { name: "Сумма в RUB" })).toHaveValue("");

    await select(user, "Валюта", "USD");
    expect(screen.queryByRole("textbox", { name: "Сумма в CNY" })).not.toBeInTheDocument();
    await select(user, "Источник курса", "Наличные");
    expect(screen.getByRole("textbox", { name: "Сумма в USD" })).toHaveValue("1");
    expect(screen.getByRole("textbox", { name: "Сумма в RUB" })).toHaveValue("2");
  });

  it("сохраняет рассчитанную сумму кошелька после обратного пересчёта и смены источника", async () => {
    const { user } = setup();
    await select(user, "Валюта", "CNY");
    await select(user, "Источник курса", "Вторая карта");

    const cny = screen.getByRole("textbox", { name: "Сумма в CNY" });
    const rub = screen.getByRole("textbox", { name: "Сумма в RUB" });
    await user.clear(rub);
    await user.type(rub, "1.234567");
    expect(cny).toHaveValue("0.61728");

    await select(user, "Источник курса", "Без пополнений");
    expect(cny).toHaveValue("0.61728");
    expect(rub).toHaveValue("");
    await select(user, "Источник курса", "Карта");
    expect(cny).toHaveValue("0.61728");
    expect(rub).toHaveValue("0.20576");
    await user.clear(cny);
    await select(user, "Источник курса", "Вторая карта");
    expect(cny).toHaveValue("");
    expect(rub).toHaveValue("");
  });

  it("пересчитывает через ручной курс и пополнение, сохраняя сумму при смене источника", async () => {
    const { user } = setup();
    await select(user, "Валюта", "VND");
    await select(user, "Источник курса", "Наличные VND");
    const vnd = screen.getByRole("textbox", { name: "Сумма в VND" });
    const rub = screen.getByRole("textbox", { name: "Сумма в RUB" });
    await user.clear(rub);
    await user.type(rub, "18");
    expect(vnd).toHaveValue("9");

    await select(user, "Источник курса", "Карта · CNY");
    expect(screen.getAllByRole("combobox")).toHaveLength(2);
    expect(vnd).toHaveValue("9");
    expect(rub).toHaveValue("1");
    expect(
      screen.getByText("По ручному курсу и последнему пополнению кошелька"),
    ).toBeInTheDocument();
    await user.clear(rub);
    await user.type(rub, "2");
    expect(vnd).toHaveValue("18");

    await select(user, "Источник курса", "Без пополнений · CNY");
    expect(vnd).toHaveValue("18");
    expect(rub).toHaveValue("");
    expect(rub).toBeDisabled();
    expect(screen.getByText(/Для расчёта по ручному курсу/)).toBeInTheDocument();

    await select(user, "Источник курса", "Наличные VND");
    expect(vnd).toHaveValue("18");
    expect(rub).toHaveValue("36");
  });

  it("добавляет валюту без кошельков и сохраняет основную валюту котировкой", async () => {
    const { user } = setup();
    await select(user, "Валюта", "JPY");
    await select(user, "Источник курса", "Карта · CNY");
    const jpy = screen.getByRole("textbox", { name: "Сумма в JPY" });
    const rub = screen.getByRole("textbox", { name: "Сумма в RUB" });
    expect(jpy).toHaveValue("1");
    expect(rub).toHaveValue("0.13333");
    await user.clear(jpy);
    await user.type(jpy, "7.5");
    expect(rub).toHaveValue("1");

    await select(user, "Валюта", "CNY");
    await user.click(screen.getByRole("combobox", { name: "Источник курса" }));
    expect(screen.getByText("Карта", { exact: true })).toBeInTheDocument();
    expect(screen.queryByText("Карта · JPY")).not.toBeInTheDocument();
  });

  it("объясняет, почему нет доступных валют", async () => {
    setup([]);
    expect(
      await screen.findByText(/Добавьте кошелёк в валюте, отличной от RUB/),
    ).toBeInTheDocument();
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
  });
});
