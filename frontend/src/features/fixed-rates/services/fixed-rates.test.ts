import { expect, it } from "vitest";
import { FakeApiClient } from "@/test/FakeApiClient";
import { getFixedRates, deleteFixedRate } from "./fixed-rates";

const signal = new AbortController().signal;
const invalidResponse = { name: "ApiError", kind: "unknown", status: null };

it("отклоняет курс с лишним десятичным знаком в списке", async () => {
  const api = new FakeApiClient(() => ({
    items: [
      {
        id: "rate",
        wallet_id: "wallet",
        target_currency_id: "rub",
        rate: "1.12345678901",
        occurred_at: "2026-01-01T12:00:00",
      },
    ],
    total: 1,
    limit: 20,
    offset: 0,
  }));
  await expect(getFixedRates(api, "ws", { limit: 20, offset: 0 }, signal)).rejects.toMatchObject(
    invalidResponse,
  );
});

it("отклоняет тело ответа удаления", async () => {
  const api = new FakeApiClient(() => ({}));
  await expect(deleteFixedRate(api, "ws", "rate")).rejects.toMatchObject(invalidResponse);
});
