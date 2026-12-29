import { describe, expect, it } from "vitest";
import {
  dayNumber,
  formatDayNumber,
  formatQuantity,
  priceAxis,
  pricePointDetails,
  priceStats,
  productCaption,
  unpricedCaption,
} from "./priceStats";

const POINT = {
  date: "2026-03-10",
  price: "80.00",
  amount: "120.00",
  quantity: "1.5",
  position_count: 2,
};

const TOTALS = {
  min_price: "80.00",
  min_date: "2026-03-10",
  max_price: "90.00",
  max_date: "2026-03-12",
  avg_price: "85.00",
  last_price: "90.00",
  change_percent: "12.50",
};

describe("priceStats", () => {
  it("подписывает единственный выбор названием, а несколько — количеством", () => {
    expect(productCaption([{ name: "Молоко", kind: "product" }])).toBe("Молоко");
    expect(
      productCaption([
        { name: "a", kind: "product" },
        { name: "b", kind: "product" },
        { name: "c", kind: "group" },
      ]),
    ).toBe("2 товара и 1 группа");
  });

  it("описывает неучтённые позиции", () => {
    expect(unpricedCaption(3, 2)).toBe(
      "Не учтено в цене: 3 позиции без единицы, 2 в других единицах",
    );
    expect(unpricedCaption(0, 0)).toBeNull();
  });

  it("строит итоги цены и скрывает отсутствующее изменение", () => {
    const rows = priceStats(TOTALS, "RUB/кг");
    expect(rows[0]).toEqual({ label: "Минимум", value: "80.00 RUB/кг · 10.03.2026" });
    expect(rows.at(-1)).toEqual({ label: "Изменение", value: "+12.50%" });
    expect(priceStats({ ...TOTALS, change_percent: null }, "RUB/кг")).toHaveLength(4);
  });

  it("показывает в подсказке цену, сумму, количество и число позиций", () => {
    expect(pricePointDetails(POINT, "RUB", "л").map((row) => row.value)).toEqual([
      "80.00 RUB/л",
      "120.00 RUB",
      "1.5 л",
      "2",
    ]);
    expect(formatQuantity("0.333333333333333333")).toBe("0.333333");
    expect(formatQuantity("0.000001")).toBe("0.000001");
  });

  it("растягивает ось дат на выбранный период", () => {
    const axis = priceAxis([POINT], {
      dateFrom: "2026-03-01T00:00:00",
      dateTo: "2026-03-31T23:59:59",
    });
    expect(axis.domain).toEqual([dayNumber("2026-03-01"), dayNumber("2026-03-31")]);
    expect(axis.ticks.map(formatDayNumber)).toEqual(["01.03", "09.03", "16.03", "24.03", "31.03"]);
  });

  it("без периода берёт границы точек и не дублирует деления", () => {
    const single = dayNumber(POINT.date);
    expect(priceAxis([POINT], {})).toEqual({ domain: [single - 1, single + 1], ticks: [single] });
    const axis = priceAxis([POINT, { ...POINT, date: "2026-03-12" }], {});
    expect(axis.ticks.map(formatDayNumber)).toEqual(["10.03", "11.03", "12.03"]);
  });
});
