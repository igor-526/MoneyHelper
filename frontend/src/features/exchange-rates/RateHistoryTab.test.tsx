import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import dayjs from "dayjs";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { CategoryType } from "@/features/categories/Category";
import type { TagFilterValue } from "@/features/tags/tagFilter";
import type * as SharedUi from "@/shared/ui";
import type { DateRangeQuery } from "@/shared/ui";
import { RateHistoryTab } from "./RateHistoryTab";
import type { CurrencySources } from "./useExchangeRates";

const state = vi.hoisted(() => ({
  workspaceId: "test-workspace",
  workspaceCurrency: { id: "rub", code: "RUB" },
  requestedPair: vi.fn(),
  requestedTagFilter: vi.fn(),
  requestedTagsType: vi.fn(),
  incomeTags: ["обмен", "бонус"] as string[],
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
vi.mock("./useExchangeRates", () => ({
  useExchangeRates: () => ({
    data: { workspace_currency: state.workspaceCurrency, currencies: state.groups },
    isPending: false,
  }),
}));
vi.mock("@/shared/ui", async (importOriginal) => ({
  ...(await importOriginal<typeof SharedUi>()),
  useCurrencies: () => ({ data: state.currencies, isPending: false }),
}));
vi.mock("@/features/tags/useTags", () => ({
  useTags: (type?: CategoryType) => {
    state.requestedTagsType(type);
    return { data: state.incomeTags, isPending: false };
  },
}));
vi.mock("./useExchangeRateHistory", () => ({
  useExchangeRateHistory: (
    base: string,
    range: DateRangeQuery,
    walletId: string,
    tagFilter?: TagFilterValue,
  ) => {
    state.requestedPair(base, walletId, range);
    state.requestedTagFilter(tagFilter);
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

describe("RateHistoryTab", () => {
  beforeEach(() => {
    state.workspaceId = "test-workspace";
    state.workspaceCurrency = { id: "rub", code: "RUB" };
    state.requestedPair.mockClear();
    state.requestedTagFilter.mockClear();
    state.requestedTagsType.mockClear();
    state.incomeTags = ["обмен", "бонус"];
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
    render(<RateHistoryTab />);

    expect(screen.getByText("Весь период")).toBeInTheDocument();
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

  it("передаёт выбранный период и флаг исключённых операций", async () => {
    render(<RateHistoryTab />);
    expect(screen.getByText("Весь период")).toBeInTheDocument();

    const toggle = screen.getByRole("checkbox", {
      name: "Включать операции «Не участвует в аналитике»",
    });
    expect(toggle).not.toBeChecked();
    await userEvent.click(toggle);
    expect(state.requestedPair).toHaveBeenLastCalledWith(
      "cny",
      undefined,
      expect.objectContaining({ includeExcluded: true }),
    );

    const today = dayjs().format("YYYY-MM-DD");
    await userEvent.click(screen.getByRole("button", { name: "Сегодня" }));
    expect(screen.getByText("Выбранный период")).toBeInTheDocument();
    expect(state.requestedPair).toHaveBeenLastCalledWith("cny", undefined, {
      includeExcluded: true,
      dateFrom: `${today}T00:00:00`,
      dateTo: `${today}T23:59:59`,
    });
  });

  it("показывает пустое состояние без нерублёвых валют", () => {
    state.groups = [];

    render(<RateHistoryTab />);

    expect(screen.getByText("Нет валют для расчёта курса к RUB")).toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: "Валюта курса" })).not.toBeInTheDocument();
  });

  it("не показывает график и агрегаты без точек", () => {
    state.points = [];

    render(<RateHistoryTab />);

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
    const { rerender } = render(<RateHistoryTab />);
    expect(state.requestedPair).toHaveBeenLastCalledWith(
      "vnd",
      undefined,
      expect.objectContaining({ includeExcluded: false }),
    );
    expect(screen.getByRole("img", { name: "График курса VND к CNY" })).toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: "Валюта котировки" })).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("combobox", { name: "Кошелёк" }));
    await userEvent.click(await screen.findByText("Кошелёк в VND"));
    expect(state.requestedPair).toHaveBeenLastCalledWith(
      "vnd",
      "wallet-vnd",
      expect.objectContaining({ includeExcluded: false }),
    );

    state.workspaceId = "other-workspace";
    rerender(<RateHistoryTab />);
    expect(state.requestedPair).toHaveBeenLastCalledWith(
      "vnd",
      undefined,
      expect.objectContaining({ includeExcluded: false }),
    );
    expect(screen.getByRole("img", { name: "График курса VND к CNY" })).toBeInTheDocument();
  });

  it("фильтрует историю курса по тегам пополнений и «Без тега» и сбрасывает при смене воркспейса", async () => {
    const { rerender } = render(<RateHistoryTab />);

    expect(state.requestedTagsType).toHaveBeenCalledWith("income");
    expect(state.requestedTagFilter).toHaveBeenLastCalledWith({});

    const tagsCombobox = screen.getByRole("combobox", { name: "Теги" });
    await userEvent.click(tagsCombobox);
    const dropdown = await waitFor(() => {
      const match = [
        ...document.querySelectorAll<HTMLElement>(
          ".ant-select-dropdown:not(.ant-select-dropdown-hidden)",
        ),
      ].at(-1);
      if (!match) throw new Error("Выпадающий список тегов не открыт");
      return match;
    });

    const optionLabels = [
      ...dropdown.querySelectorAll<HTMLElement>(".ant-select-item-option-content"),
    ].map((node) => node.textContent);
    expect(optionLabels).toEqual([
      "Выбрать всё",
      "Инвертировать выбор",
      "обмен",
      "бонус",
      "Без тега",
    ]);

    await userEvent.click(within(dropdown).getByText("обмен"));
    expect(state.requestedTagFilter).toHaveBeenLastCalledWith({ tags: ["обмен"], untagged: false });

    await userEvent.click(within(dropdown).getByText("Без тега"));
    expect(state.requestedTagFilter).toHaveBeenLastCalledWith({ tags: ["обмен"], untagged: true });
    await userEvent.click(within(dropdown).getByText("обмен"));
    expect(state.requestedTagFilter).toHaveBeenLastCalledWith({ untagged: true });
    await userEvent.click(within(dropdown).getByText("Без тега"));
    expect(state.requestedTagFilter).toHaveBeenLastCalledWith({});
    expect(state.requestedPair).toHaveBeenLastCalledWith(
      "cny",
      undefined,
      expect.objectContaining({ includeExcluded: false }),
    );
    expect(screen.getByRole("img", { name: "График курса CNY к RUB" })).toBeInTheDocument();
    await userEvent.click(within(dropdown).getByText("обмен"));

    // Смена воркспейса сбрасывает выбранный фильтр тегов
    state.workspaceId = "other-workspace";
    rerender(<RateHistoryTab />);
    expect(state.requestedTagFilter).toHaveBeenLastCalledWith({});
  });

  it("при выборе только «Без тега» и отсутствии точек показывает пустое состояние графика", async () => {
    state.points = [];
    render(<RateHistoryTab />);

    await userEvent.click(screen.getByRole("combobox", { name: "Теги" }));
    const dropdown = await waitFor(() => {
      const match = [
        ...document.querySelectorAll<HTMLElement>(
          ".ant-select-dropdown:not(.ant-select-dropdown-hidden)",
        ),
      ].at(-1);
      if (!match) throw new Error("Выпадающий список тегов не открыт");
      return match;
    });
    await userEvent.click(within(dropdown).getByText("Без тега"));

    expect(state.requestedTagFilter).toHaveBeenLastCalledWith({ untagged: true });
    expect(screen.getByText("Нет данных о курсе за выбранный период")).toBeInTheDocument();
  });
});
