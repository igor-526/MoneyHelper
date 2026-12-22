import { describe, expect, it } from "vitest";
import { spendingStats } from "./spendingStats";

describe("spendingStats", () => {
  it("учитывает нулевые дни", () => {
    expect(
      spendingStats([
        { day: "2026-01-01", amount: "10.00" },
        { day: "2026-01-02", amount: "0" },
        { day: "2026-01-03", amount: "20.00" },
      ]),
    ).toEqual([
      { label: "Сумма", value: "30" },
      { label: "Минимум", value: "0" },
      { label: "Максимум", value: "20" },
      { label: "Средняя", value: "10" },
      { label: "Медиана", value: "10" },
    ]);
  });

  it("считает медиану чётного ряда без float", () => {
    const result = spendingStats(
      ["0.00", "10.00", "20.00", "30.00"].map((amount, index) => ({ day: String(index), amount })),
    );
    expect(result.find((item) => item.label === "Медиана")?.value).toBe("15");
  });

  it("округляет среднее до двух знаков и для целых сумм", () => {
    const result = spendingStats(
      ["0", "0", "1"].map((amount, index) => ({ day: String(index), amount })),
    );
    expect(result.find((item) => item.label === "Средняя")?.value).toBe("0.33");
  });

  it("для пустой серии возвращает пустой список", () => {
    expect(spendingStats([])).toEqual([]);
  });
});

it("сумма сохраняет точность десятичных значений", () => {
  expect(
    spendingStats([
      { day: "2026-01-01", amount: "0.10" },
      { day: "2026-01-02", amount: "0.20" },
    ]).find((stat) => stat.label === "Сумма")?.value,
  ).toBe("0.3");
});
