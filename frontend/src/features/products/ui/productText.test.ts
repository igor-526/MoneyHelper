import { expect, it } from "vitest";
import { divideMoney, formatUnitPrice, purchaseLabel } from "./productText";
import type { Product } from "@/types/api/products";

const product = (patch: Partial<Product>): Product => ({
  id: "p1",
  name: "Молоко",
  purchase_count: 2,
  last_purchase_date: "2026-12-28T10:00:00Z",
  last_amount: "40.00000000",
  last_quantity: "2",
  last_unit: "кг",
  last_currency_code: "CNY",
  group_count: 0,
  ...patch,
});

it("делит стоимость на количество без двоичной дроби", () => {
  expect(divideMoney("40.00000000", "2")).toBe("20.00000000");
  expect(divideMoney("10", "3")).toBe("3.33333333");
});

it("показывает цену за единицу и ноль покупок", () => {
  expect(formatUnitPrice(product({}))).toBe("20.00 CNY за кг, 28.12.2026");
  expect(purchaseLabel(0)).toBe("0 покупок");
  expect(formatUnitPrice(product({ purchase_count: 0 }))).toBeNull();
});
