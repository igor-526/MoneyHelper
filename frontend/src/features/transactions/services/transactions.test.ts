import { expect, it } from "vitest";
import { FakeApiClient } from "@/test/FakeApiClient";
import { getTransaction, getTopups, operationBatch } from "./transactions";

const signal = new AbortController().signal;
const invalidResponse = { name: "ApiError", kind: "unknown", status: null };

const operation = {
  id: "op",
  wallet_id: "wallet",
  category_id: "category",
  legs: [{ currency_id: "rub", amount: "10" }],
  occurred_at: "2026-01-01T12:00:00",
  exclude_from_analytics: false,
  positions: [],
  comment: null,
  created_at: "2026-01-01T12:00:00Z",
  updated_at: null,
};

it("подставляет значения по умолчанию только для необязательных полей", async () => {
  const api = new FakeApiClient(() => operation);
  await expect(getTransaction(api, "ws", "op", signal)).resolves.toEqual({
    ...operation,
    tags: [],
    files: [],
    workspace_amount: null,
    auto_topup_amount: null,
  });
});

it.each([
  { exclude_from_analytics: undefined },
  { comment: undefined },
  { legs: [{ currency_id: "rub", amount: 10 }] },
  { files: [{ id: "file" }] },
  { tags: null },
  { positions: undefined },
  { positions: null },
  { positions: [{ id: "invalid", amount: 17 }] },
])("отклоняет неверные поля расхода: %j", async (fields) => {
  const api = new FakeApiClient(() => ({ ...operation, ...fields }));
  await expect(getTransaction(api, "ws", "op", signal)).rejects.toMatchObject(invalidResponse);
});

it("проверяет ссылку на расход в списке пополнений", async () => {
  const api = new FakeApiClient(() => ({
    items: [{ ...operation, linked_expense_id: "" }],
    total: 1,
    limit: 20,
    offset: 0,
  }));
  await expect(getTopups(api, "ws", {}, { limit: 20, offset: 0 }, signal)).rejects.toMatchObject(
    invalidResponse,
  );
});

it("отклоняет непустой ответ массовой операции", async () => {
  const api = new FakeApiClient(() => null);
  await expect(
    operationBatch(api, "ws", "expense", { kind: "delete", ids: ["op"] }),
  ).rejects.toMatchObject(invalidResponse);
});

it("читает название и единицу измерения по числу символов Unicode", async () => {
  const position = {
    id: "4357c90a-edc7-4132-9a12-93ad006c99a8",
    name: "🍎".repeat(300),
    unit: "📦".repeat(40),
    quantity: "0.00000001",
    amount: "0",
  };
  const api = new FakeApiClient(() => ({ ...operation, positions: [position] }));
  await expect(getTransaction(api, "ws", "op", signal)).resolves.toMatchObject({
    positions: [position],
  });
  const tooLong = new FakeApiClient(() => ({
    ...operation,
    positions: [{ ...position, name: position.name + "🍎" }],
  }));
  await expect(getTransaction(tooLong, "ws", "op", signal)).rejects.toMatchObject(invalidResponse);
});
