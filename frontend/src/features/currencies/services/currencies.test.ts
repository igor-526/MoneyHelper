import { expect, it } from "vitest";
import { FakeApiClient } from "@/test/FakeApiClient";
import { getCurrencies } from "./currencies";

const error = { kind: "unknown", status: null };

it("отклоняет дробное число знаков до преобразования валюты", async () => {
  const api = new FakeApiClient(() => ({
    items: [{ id: "cur", name: "Рубль", code: "RUB", decimal_places: 1.5 }],
    total: 1,
    limit: 100,
    offset: 0,
  }));
  await expect(getCurrencies(api, new AbortController().signal)).rejects.toMatchObject(error);
});
