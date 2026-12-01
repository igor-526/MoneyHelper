import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { CurrencySources } from "@/features/exchange-rates/useExchangeRates";
import type * as SharedUi from "@/shared/ui";
import { RateMode } from "./RateMode";

const state = vi.hoisted(() => ({
  workspaceId: "test-workspace",
  workspaceCurrency: { id: "rub", code: "RUB" },
  requestedPair: vi.fn(),
  groups: [] as CurrencySources[],
  currencies: [
    { id: "rub", code: "RUB", name: "Рубль", decimalPlaces: 2 },
    { id: "cny", code: "CNY", name: "Юань", decimalPlaces: 2 },
    { id: "vnd", code: "VND", name: "Донг", decimalPlaces: 0 },
    { id: "usdt", code: "USDT", name: "Tether", decimalPlaces: 8 },
  ],
  walletPoints: {} as Record<string, { date: string; rate: string }[]>,
  points: [
    { date: "2026-01-01", rate: "10.0000000000" },
    { date: "2026-01-03", rate: "14.0000000000" },
  ],
}));

vi.mock("@/features/workspaces/WorkspaceContext", () => ({
  useCurrentWorkspaceId: () => state.workspaceId,
}));
vi.mock("@/features/exchange-rates/useExchangeRates", () => ({
  useExchangeRates: () => ({
    data: { workspace_currency: state.workspaceCurrency, currencies: state.groups },
    isPending: false,
  }),
}));
vi.mock("@/shared/ui", async (importOriginal) => ({
  ...(await importOriginal<typeof SharedUi>()),
  useCurrencies: () => ({ data: state.currencies, isPending: false }),
}));
vi.mock("./useExchangeRateHistory", () => ({
  useExchangeRateHistory: (base: string, _range: unknown, walletId: string) => {
    state.requestedPair(base, walletId);
    return {
      data: {
        base_currency_id: base,
        quote_currency_id: state.workspaceCurrency.id,
        points: state.points,
        wallet_points: state.walletPoints,
      },
      isPending: false,
    };
  },
}));

describe("RateMode", () => {
  beforeEach(() => {
    state.workspaceId = "test-workspace";
    state.workspaceCurrency = { id: "rub", code: "RUB" };
    state.requestedPair.mockClear();
    state.groups = [
      {
        currency: { id: "cny", code: "CNY" },
        wallets: [{ id: "wallet-cny", name: "CNY", rate: null }],
      },
    ];
    state.walletPoints = {};
    state.points = [
      { date: "2026-01-01", rate: "10.0000000000" },
      { date: "2026-01-03", rate: "14.0000000000" },
    ];
  });

  it("подписывает ряды с наблюдениями и берёт агрегаты из общих точек", () => {
    const wallets = state.groups[0]!.wallets;
    wallets.push({ ...wallets[0]!, id: "wallet-empty", name: "Кошелёк без наблюдений" });
    state.groups.push({
      currency: { id: "usdt", code: "USDT" },
      wallets: [
        {
          id: "wallet-upay",
          name: "UPay",
          rate: { wallet_amount: "1", workspace_amount: "80" },
          fixed_rates: [{ target_currency: { id: "cny", code: "CNY" }, rate: "8" }],
        },
      ],
    });
    state.walletPoints = {
      "wallet-cny": [{ date: "2026-01-01", rate: "9" }],
      "wallet-upay": [{ date: "2026-01-03", rate: "20" }],
    };
    render(<RateMode range={{}} />);

    expect(screen.getByText("CNY — Юань")).toBeInTheDocument();
    expect(screen.getByLabelText("Кошельки на графике")).toHaveTextContent("CNYUPay");
    expect(screen.queryByText("Кошелёк без наблюдений")).not.toBeInTheDocument();
    expect(screen.queryByText("Сумма")).not.toBeInTheDocument();
    expect(screen.getByRole("img", { name: "График курса CNY к RUB" })).toBeInTheDocument();
    expect(screen.getByRole("table", { name: "Статистика курса" })).toHaveTextContent(
      "10 RUB за 1 CNY",
    );
    expect(screen.getByRole("table", { name: "Статистика курса" })).toHaveTextContent(
      "14 RUB за 1 CNY",
    );
    expect(screen.getByRole("table", { name: "Статистика курса" })).toHaveTextContent(
      "12 RUB за 1 CNY",
    );
  });

  it("показывает пустое состояние без нерублёвых валют", () => {
    state.groups = [];

    render(<RateMode range={{}} />);

    expect(screen.getByText("Нет валют для расчёта курса к RUB")).toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: "Валюта курса" })).not.toBeInTheDocument();
  });

  it("не показывает график и агрегаты без точек", () => {
    state.points = [];

    render(<RateMode range={{}} />);

    expect(screen.getByText("Нет данных о курсе за выбранный период")).toBeInTheDocument();
    expect(screen.queryByRole("table", { name: "Статистика курса" })).not.toBeInTheDocument();
  });

  it("сохраняет основную котировку и сбрасывает фильтр кошелька в другом воркспейсе", async () => {
    state.workspaceCurrency = { id: "cny", code: "CNY" };
    state.groups = [
      {
        currency: { id: "vnd", code: "VND" },
        wallets: [{ id: "wallet-vnd", name: "Кошелёк в VND", rate: null }],
      },
    ];
    const { rerender } = render(<RateMode range={{}} />);
    expect(state.requestedPair).toHaveBeenLastCalledWith("vnd", undefined);
    expect(screen.getByRole("img", { name: "График курса VND к CNY" })).toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: "Валюта котировки" })).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("combobox", { name: "Кошелёк" }));
    await userEvent.click(await screen.findByText("Кошелёк в VND"));
    expect(state.requestedPair).toHaveBeenLastCalledWith("vnd", "wallet-vnd");

    state.workspaceId = "other-workspace";
    rerender(<RateMode range={{}} />);
    expect(state.requestedPair).toHaveBeenLastCalledWith("vnd", undefined);
    expect(screen.getByRole("img", { name: "График курса VND к CNY" })).toBeInTheDocument();
  });
});
