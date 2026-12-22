import { expect, it } from "vitest";
import { FakeApiClient } from "@/test/FakeApiClient";
import { getAnalytics } from "./analytics";

const signal = new AbortController().signal;
const invalidResponse = { name: "ApiError", kind: "unknown", status: null };

it("отклоняет число вместо строки суммы в группе", async () => {
  const api = new FakeApiClient(() => ({
    display_currency_id: "rub",
    buckets: [{ group_key: "wallet", income: "0", expense: 12 }],
    unconverted_currencies: [],
  }));
  await expect(getAnalytics(api, "ws", { groupBy: "wallet" }, signal)).rejects.toMatchObject(
    invalidResponse,
  );
});
