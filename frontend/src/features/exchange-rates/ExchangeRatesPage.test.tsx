import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { FakeApiClient } from "@/test/FakeApiClient";
import { renderApp } from "@/test/renderApp";
import { DEFAULT_WORKSPACE, withSession } from "@/test/session";

const WORKSPACE_CURRENCY = { id: DEFAULT_WORKSPACE.currency_id, code: "RUB" };
const SOURCES = [
  {
    currency: { id: "cny", code: "CNY" },
    wallets: [
      { id: "card", name: "Карта", rate: { wallet_amount: "3", workspace_amount: "1" } },
      { id: "empty", name: "Без пополнений", rate: null },
    ],
  },
  {
    currency: { id: "usd", code: "USD" },
    wallets: [
      { id: "cash", name: "Наличные", rate: { wallet_amount: "1", workspace_amount: "2" } },
    ],
  },
];

function setup(currencies = SOURCES) {
  const api = new FakeApiClient(
    withSession(({ path }) => {
      if (path === `/api/workspaces/${DEFAULT_WORKSPACE.id}/exchange-rates`) {
        return { workspace_currency: WORKSPACE_CURRENCY, currencies };
      }
      throw new Error(`Неожиданный запрос ${path}`);
    }),
  );
  renderApp({ apiClient: api, path: "/exchange-rates" });
  return { user: userEvent.setup(), api };
}

async function select(user: ReturnType<typeof userEvent.setup>, label: string, option: string) {
  await user.click(await screen.findByRole("combobox", { name: label }));
  await user.click(await screen.findByText(option, { exact: true }));
}

describe("вкладка «Курс»", () => {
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
    for (const code of ["CNY", "RUB"]) {
      const input = screen.getByRole("textbox", { name: `Сумма в ${code}` });
      expect(input).toBeDisabled();
      expect(input).toHaveValue("");
    }

    await select(user, "Валюта", "USD");
    expect(screen.queryByRole("textbox", { name: "Сумма в CNY" })).not.toBeInTheDocument();
    await select(user, "Источник курса", "Наличные");
    expect(screen.getByRole("textbox", { name: "Сумма в USD" })).toHaveValue("1");
    expect(screen.getByRole("textbox", { name: "Сумма в RUB" })).toHaveValue("2");
  });

  it("объясняет, почему нет доступных валют", async () => {
    setup([]);
    expect(
      await screen.findByText(/Добавьте кошелёк в валюте, отличной от RUB/),
    ).toBeInTheDocument();
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
  });
});
