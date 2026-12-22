import { expect, it } from "vitest";
import { FakeApiClient } from "@/test/FakeApiClient";
import { getExchangeRateHistory, getExchangeRates } from "./exchange-rates";

const signal = new AbortController().signal;
const invalidResponse = { name: "ApiError", kind: "unknown", status: null };

it("проверяет даты точек отдельных кошельков", async () => {
  const api = new FakeApiClient(() => ({
    base_currency_id: "cny",
    quote_currency_id: "rub",
    points: [],
    wallet_points: { wallet: [{ date: "2026-02-30", rate: "10" }] },
  }));
  await expect(
    getExchangeRateHistory(api, "ws", "cny", {}, undefined, {}, signal),
  ).rejects.toMatchObject(invalidResponse);
});

it("требует список фиксированных курсов даже при отсутствии пополнений", async () => {
  const api = new FakeApiClient(() => ({
    workspace_currency: { id: "rub", code: "RUB" },
    currencies: [
      {
        currency: { id: "cny", code: "CNY" },
        wallets: [{ id: "wallet", name: "Карта", rate: null }],
      },
    ],
  }));
  await expect(getExchangeRates(api, "ws", signal)).rejects.toMatchObject(invalidResponse);
});
