import { expect, it } from "vitest";
import { FakeApiClient } from "@/test/FakeApiClient";
import {
  addProductGroupLinks,
  createProductGroup,
  deleteProductGroup,
  getForbiddenParents,
  getProduct,
  listProducts,
} from "./products";

const error = { kind: "unknown", status: null };
const signal = new AbortController().signal;

const product = {
  id: "p1",
  name: "Молоко",
  purchase_count: 1,
  last_purchase_date: "2026-12-01T00:00:00Z",
  last_amount: "10.00",
  last_quantity: "1",
  last_unit: "л",
  last_currency_code: "CNY",
  group_count: 0,
};

it("передаёт signal и ungrouped в список товаров", async () => {
  const api = new FakeApiClient(() => ({ items: [product], total: 1, limit: 20, offset: 0 }));
  await listProducts(api, "ws", { ungrouped: true, limit: 20, offset: 0 }, signal);
  expect(api.requests[0]).toMatchObject({
    method: "GET",
    path: "/api/workspaces/ws/products",
    query: { ungrouped: true, limit: 20, offset: 0 },
    signal,
  });
});

it("отклоняет товар без кода валюты", async () => {
  const { last_currency_code: currency, ...broken } = product;
  expect(currency).toBe("CNY");
  const api = new FakeApiClient(() => ({ items: [broken], total: 1, limit: 20, offset: 0 }));
  await expect(listProducts(api, "ws", { limit: 20, offset: 0 }, signal)).rejects.toMatchObject(
    error,
  );
});

it("отклоняет карточку товара без списка групп", async () => {
  await expect(
    getProduct(new FakeApiClient(() => product), "ws", "p1", signal),
  ).rejects.toMatchObject(error);
});

it("отклоняет запрещённых родителей без ids", async () => {
  await expect(
    getForbiddenParents(new FakeApiClient(() => ({})), "ws", "g1", signal),
  ).rejects.toMatchObject(error);
});

it("отклоняет созданную группу без счётчиков", async () => {
  await expect(
    createProductGroup(new FakeApiClient(() => ({ id: "g1", name: "Молоко" })), "ws", {
      name: "Молоко",
    }),
  ).rejects.toMatchObject(error);
});

it("отклоняет тело ответа при удалении группы", async () => {
  await expect(deleteProductGroup(new FakeApiClient(() => ({})), "ws", "g1")).rejects.toMatchObject(
    error,
  );
});

it("отклоняет тело ответа при добавлении связей", async () => {
  await expect(
    addProductGroupLinks(new FakeApiClient(() => ({ ok: true })), "ws", {
      parent_ids: ["g1"],
      product_ids: ["p1"],
      group_ids: [],
    }),
  ).rejects.toMatchObject(error);
});
