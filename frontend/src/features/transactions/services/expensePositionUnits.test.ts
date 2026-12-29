import { expect, it } from "vitest";
import { FakeApiClient } from "@/test/FakeApiClient";
import { getExpensePositionUnits } from "./expensePositionUnits";

const unit = { code: "кг", label: "Килограмм", aliases: ["kilo"], base_code: "кг", factor: "1" };
const signal = new AbortController().signal;

it("загружает глобальный справочник с сигналом отмены и сохраняет точную строку коэффициента", async () => {
  const gram = {
    code: "г",
    label: "Грамм",
    aliases: [],
    base_code: "кг",
    factor: "0.001000000000",
  };
  const api = new FakeApiClient(() => [gram, unit]);
  await expect(getExpensePositionUnits(api, signal)).resolves.toEqual([gram, unit]);
  expect(api.requests).toEqual([{ method: "GET", path: "/api/expense-position-units", signal }]);
});

it.each(
  [
    [{ ...unit, factor: 1 }],
    [{ ...unit, factor: "0.0" }],
    [{ ...unit, base_code: "г" }],
    [unit, unit],
  ].map((units) => ({ units })),
)("отклоняет повреждённый справочник $units", async ({ units }) => {
  const api = new FakeApiClient(() => units);
  await expect(getExpensePositionUnits(api, signal)).rejects.toMatchObject({ kind: "unknown" });
});
