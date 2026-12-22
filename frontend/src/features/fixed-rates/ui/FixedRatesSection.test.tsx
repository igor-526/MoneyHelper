import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import dayjs from "dayjs";
import { describe, expect, it } from "vitest";
import { FakeApiClient } from "@/test/FakeApiClient";
import { renderApp } from "@/test/renderApp";
import { DEFAULT_WORKSPACE, withSession } from "@/test/session";
import type { FixedRate, FixedRateValues } from "@/types/api/fixed-rates";

const ROOT = `/api/workspaces/${DEFAULT_WORKSPACE.id}`;
const RUB = { id: DEFAULT_WORKSPACE.currency_id, code: "RUB", name: "Рубль", decimal_places: 2 };
const USDT = { id: "usdt", code: "USDT", name: "Tether", decimal_places: 8 };
const CNY = { id: "cny", code: "CNY", name: "Юань", decimal_places: 2 };
const WALLET = {
  id: "wallet-usdt",
  name: "UPay",
  currency_id: USDT.id,
  workspace_count: 1,
  auto_topup_category_id: null,
  icon: "wallet",
  created_at: "2026-01-01T00:00:00Z",
  updated_at: null,
};

const ENTRY: FixedRate = {
  id: "fixed-rate",
  wallet_id: WALLET.id,
  target_currency_id: CNY.id,
  rate: "7.2",
  occurred_at: "2026-11-29T18:05:30",
};

function setup(entries: FixedRate[] = []) {
  let records = entries;
  const page = <T,>(items: T[]) => ({ items, total: items.length, limit: 20, offset: 0 });
  const api = new FakeApiClient(
    withSession(({ method, path, body, query }) => {
      if (path === "/api/currencies") return page([RUB, USDT, CNY]);
      if (path === `${ROOT}/wallets`) return page([WALLET]);
      if (path === `${ROOT}/categories`) return page([]);
      if (path === `${ROOT}/analytics`) {
        return { display_currency_id: RUB.id, buckets: [], unconverted_currencies: [] };
      }
      if (path === `${ROOT}/analytics/rates`) {
        const base = query?.currency_id;
        const points =
          records.length > 0 && base === CNY.id ? [{ date: "2026-11-30", rate: "11.04" }] : [];
        return {
          base_currency_id: base,
          quote_currency_id: RUB.id,
          points,
          wallet_points: { [WALLET.id]: points },
        };
      }
      if (path === `${ROOT}/exchange-rates`) {
        return {
          workspace_currency: RUB,
          currencies: [
            {
              currency: USDT,
              wallets: [
                {
                  id: WALLET.id,
                  name: WALLET.name,
                  rate: { wallet_amount: "2", workspace_amount: "160" },
                  fixed_rates: records
                    .slice(0, 1)
                    .map(({ rate }) => ({ target_currency: CNY, rate })),
                },
              ],
            },
          ],
        };
      }
      if (!path.startsWith(`${ROOT}/fixed-rates`)) throw new Error(`Неожиданный запрос ${path}`);
      if (method === "DELETE") {
        records = [];
        return undefined;
      }
      if (method === "PUT" || method === "POST") {
        const entry = { ...(body as FixedRateValues), id: "fixed-rate" };
        records = [entry];
        return entry;
      }
      return page(records);
    }),
  );
  return { user: userEvent.setup(), api };
}

async function choose(user: ReturnType<typeof userEvent.setup>, label: string, option: string) {
  const combobox = await screen.findByRole("combobox", { name: label });
  if (combobox.getAttribute("aria-expanded") !== "true") await user.click(combobox);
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

describe("ручные курсы", () => {
  it("создаёт ручной курс во вкладке без ссылки «К конвертеру» и дублирующего h3", async () => {
    const { user, api } = setup();
    renderApp({ apiClient: api, path: "/exchange-rates/fixed-rates" });

    await user.click(await screen.findByRole("button", { name: "Добавить курс" }));
    expect(screen.queryByRole("link", { name: "К конвертеру" })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Ручные курсы" })).not.toBeInTheDocument();

    await choose(user, "Кошелёк", WALLET.name);
    await choose(user, "Валюта котировки", CNY.code);
    const form = within(screen.getByRole("dialog"));
    fireEvent.change(form.getByRole("textbox", { name: "Курс за 1 USDT" }), {
      target: { value: "7,2" },
    });
    fireEvent.change(form.getByLabelText("Дата"), { target: { value: "2026-11-29" } });
    fireEvent.change(form.getByLabelText("Время"), { target: { value: "18:05:30" } });
    await user.click(form.getByRole("button", { name: "Добавить" }));
    expect(await screen.findByText("7.2 CNY за 1 USDT")).toBeInTheDocument();
    expect(api.requests).toContainEqual(
      expect.objectContaining({
        method: "POST",
        path: `${ROOT}/fixed-rates`,
        body: {
          wallet_id: WALLET.id,
          target_currency_id: CNY.id,
          rate: "7.2",
          occurred_at: "2026-11-29T18:05:30",
        },
      }),
    );
  });

  it("редактирует ручной курс и обновляет результат в калькуляторе", async () => {
    const { user, api } = setup([ENTRY]);
    renderApp({ apiClient: api, path: "/exchange-rates" });
    await screen.findByRole("combobox", { name: "Валюта" });
    await user.click(
      within(screen.getByRole("radiogroup", { name: "Раздел курса" })).getByText("Ручные курсы"),
    );
    await user.click(await screen.findByRole("button", { name: "Редактировать" }));
    const amount = await screen.findByRole("textbox", { name: "Курс за 1 USDT" });
    expect(amount).toHaveValue("7.2");
    fireEvent.change(amount, { target: { value: "7.5" } });
    await user.click(screen.getByRole("button", { name: "Сохранить" }));
    expect(await screen.findByText("7.5 CNY за 1 USDT")).toBeInTheDocument();
    expect(api.requests).toContainEqual(
      expect.objectContaining({
        method: "PUT",
        path: `${ROOT}/fixed-rates/${ENTRY.id}`,
        body: {
          wallet_id: WALLET.id,
          target_currency_id: CNY.id,
          rate: "7.5",
          occurred_at: ENTRY.occurred_at,
        },
      }),
    );

    await user.click(
      within(screen.getByRole("radiogroup", { name: "Раздел курса" })).getByText("Калькулятор"),
    );
    await choose(user, "Валюта", CNY.code);
    await choose(user, "Источник курса", `${WALLET.name} · ${USDT.code}`);
    await waitFor(() =>
      expect(screen.getByRole("textbox", { name: "Сумма в RUB" })).toHaveValue("10.66667"),
    );
  });

  it("удаляет ручной курс после подтверждения и убирает валюту из калькулятора", async () => {
    const { user, api } = setup([ENTRY]);
    renderApp({ apiClient: api, path: "/exchange-rates" });
    await screen.findByRole("combobox", { name: "Валюта" });
    await user.click(
      within(screen.getByRole("radiogroup", { name: "Раздел курса" })).getByText("Ручные курсы"),
    );
    await user.click(await screen.findByRole("button", { name: "Редактировать" }));
    await user.click(await screen.findByRole("button", { name: "Удалить" }));
    await user.click(
      within(await screen.findByRole("tooltip")).getByRole("button", { name: "Удалить" }),
    );
    expect(await screen.findByText("Нет ручных курсов")).toBeInTheDocument();
    expect(api.requests).toContainEqual(
      expect.objectContaining({ method: "DELETE", path: `${ROOT}/fixed-rates/${ENTRY.id}` }),
    );

    await user.click(
      within(screen.getByRole("radiogroup", { name: "Раздел курса" })).getByText("Калькулятор"),
    );
    await user.click(await screen.findByRole("combobox", { name: "Валюта" }));
    expect(await screen.findByText(USDT.code, { exact: true })).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.queryByText(CNY.code, { exact: true })).not.toBeInTheDocument(),
    );
  });

  it("сохраняет локальное время существующей записи с точностью до микросекунд", async () => {
    const entry = {
      id: "previous",
      wallet_id: WALLET.id,
      target_currency_id: CNY.id,
      rate: "7.12",
      occurred_at: "2026-03-08T02:30:00.123456",
    };
    const { user, api } = setup([entry]);
    renderApp({ apiClient: api, path: "/exchange-rates?tab=fixed-rates" });

    expect(await screen.findByText("08.03.2026 02:30:00.123456")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Редактировать" }));
    await user.click(await screen.findByRole("button", { name: "Сохранить" }));
    expect(api.requests).toContainEqual(
      expect.objectContaining({
        method: "PUT",
        path: `${ROOT}/fixed-rates/${entry.id}`,
        body: expect.objectContaining({ occurred_at: entry.occurred_at }),
      }),
    );
  });

  it("показывает кросс-курс в основной валюте во вкладке «Курс» и фильтрует его по кошельку и периоду", async () => {
    const { user, api } = setup([
      {
        id: "later",
        wallet_id: WALLET.id,
        target_currency_id: CNY.id,
        rate: "7.1234567890",
        occurred_at: "2026-11-30T11:00:00",
      },
      {
        id: "earlier",
        wallet_id: WALLET.id,
        target_currency_id: CNY.id,
        rate: "7.12",
        occurred_at: "2026-11-30T10:00:00",
      },
    ]);
    renderApp({ apiClient: api, path: "/exchange-rates?tab=rate" });
    await choose(user, "Валюта курса", "CNY — Юань");
    expect(screen.queryByRole("combobox", { name: "Валюта котировки" })).not.toBeInTheDocument();
    expect(await screen.findByRole("img", { name: "График курса CNY к RUB" })).toBeInTheDocument();
    expect(screen.getByLabelText("Кошельки на графике")).toHaveTextContent("UPay");
    expect(screen.getByRole("table", { name: "Статистика курса" })).toHaveTextContent(
      "11.04 RUB за 1 CNY",
    );

    const today = dayjs().format("YYYY-MM-DD");
    await user.click(screen.getByRole("button", { name: "Сегодня" }));
    await choose(user, "Кошелёк", WALLET.name);
    expect(await screen.findByRole("img", { name: "График курса CNY к RUB" })).toBeInTheDocument();
    expect(api.requests).toContainEqual(
      expect.objectContaining({
        method: "GET",
        path: `${ROOT}/analytics/rates`,
        query: expect.objectContaining({
          currency_id: CNY.id,
          wallet_id: WALLET.id,
          date_from: `${today}T00:00:00`,
          date_to: `${today}T23:59:59.999999`,
        }),
      }),
    );
  });

  it("показывает в списке кошельков формы ручного курса только кошельки без кнопок создания и подключения", async () => {
    const { user, api } = setup();
    renderApp({ apiClient: api, path: "/exchange-rates?tab=fixed-rates" });

    await user.click(await screen.findByRole("button", { name: "Добавить курс" }));
    await user.click(await screen.findByRole("combobox", { name: "Кошелёк" }));

    expect(await screen.findByText(WALLET.name)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Создать кошелёк" })).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Подключить существующий кошелёк" }),
    ).not.toBeInTheDocument();
  });
});
