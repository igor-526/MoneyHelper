import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type * as SharedUi from "@/shared/ui";
import { RateMode } from "./RateMode";

const state = vi.hoisted(() => ({
  workspaceId: "test-workspace",
  workspaceCurrencyId: "rub",
  requestedPair: vi.fn(),
  wallets: [
    {
      id: "wallet-cny",
      currency_id: "cny",
      name: "CNY",
      icon: "wallet",
      created_at: "",
      updated_at: null,
    },
  ],
  currencies: [
    { id: "rub", code: "RUB", name: "Рубль", decimalPlaces: 2 },
    { id: "cny", code: "CNY", name: "Юань", decimalPlaces: 2 },
    { id: "vnd", code: "VND", name: "Донг", decimalPlaces: 0 },
  ],
  walletPoints: {} as Record<string, { date: string; rate: string }[]>,
  points: [
    { date: "2026-01-01", rate: "10.0000000000" },
    { date: "2026-01-03", rate: "14.0000000000" },
  ],
}));

vi.mock("@/features/workspaces/useCurrentWorkspace", () => ({
  useCurrentWorkspace: () => ({ id: state.workspaceId, currency_id: state.workspaceCurrencyId }),
}));
vi.mock("@/features/wallets/useWallets", () => ({
  useWallets: () => ({ data: state.wallets, isPending: false }),
}));
vi.mock("@/shared/ui", async (importOriginal) => ({
  ...(await importOriginal<typeof SharedUi>()),
  useCurrencies: () => ({ data: state.currencies, isPending: false }),
}));
vi.mock("./useExchangeRateHistory", () => ({
  useExchangeRateHistory: (base: string, _range: unknown, quote: string) => {
    state.requestedPair(base, quote);
    return {
      data: {
        base_currency_id: base,
        quote_currency_id: quote,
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
    state.workspaceCurrencyId = "rub";
    state.requestedPair.mockClear();
    state.wallets = [
      {
        id: "wallet-cny",
        currency_id: "cny",
        name: "CNY",
        icon: "wallet",
        created_at: "",
        updated_at: null,
      },
    ];
    state.walletPoints = {};
    state.points = [
      { date: "2026-01-01", rate: "10.0000000000" },
      { date: "2026-01-03", rate: "14.0000000000" },
    ];
  });

  it("подписывает ряды с наблюдениями и берёт агрегаты из общих точек", () => {
    state.wallets.push(
      { ...state.wallets[0]!, id: "wallet-second", name: "Второй кошелёк" },
      { ...state.wallets[0]!, id: "wallet-empty", name: "Кошелёк без наблюдений" },
    );
    state.walletPoints = {
      "wallet-cny": [{ date: "2026-01-01", rate: "9" }],
      "wallet-second": [{ date: "2026-01-03", rate: "20" }],
    };
    render(<RateMode range={{}} />);

    expect(screen.getByText("CNY — Юань")).toBeInTheDocument();
    expect(screen.getByLabelText("Кошельки на графике")).toHaveTextContent("CNYВторой кошелёк");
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
    state.wallets = [];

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

  it("позволяет переключить котировку на RUB и сбрасывает выбор в другом воркспейсе", async () => {
    state.workspaceCurrencyId = "cny";
    state.wallets = [{ ...state.wallets[0]!, currency_id: "vnd" }];
    const { rerender } = render(<RateMode range={{}} />);
    expect(state.requestedPair).toHaveBeenLastCalledWith("vnd", "cny");
    expect(screen.getByRole("img", { name: "График курса VND к CNY" })).toBeInTheDocument();

    await userEvent.click(screen.getByRole("combobox", { name: "Валюта котировки" }));
    await userEvent.click(await screen.findByText("RUB — Рубль"));
    expect(state.requestedPair).toHaveBeenLastCalledWith("cny", "rub");
    expect(screen.getByRole("img", { name: "График курса CNY к RUB" })).toBeInTheDocument();

    state.workspaceId = "other-workspace";
    rerender(<RateMode range={{}} />);
    expect(state.requestedPair).toHaveBeenLastCalledWith("vnd", "cny");
    expect(screen.getByRole("img", { name: "График курса VND к CNY" })).toBeInTheDocument();

    state.workspaceId = "test-workspace";
    rerender(<RateMode range={{}} />);
    expect(state.requestedPair).toHaveBeenLastCalledWith("vnd", "cny");
  });
});
