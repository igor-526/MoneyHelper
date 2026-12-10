import { describe, expect, it } from "vitest";
import type { Category } from "@/features/categories/Category";
import {
  buildCategoryGroups,
  type CategoryRow,
  foldRows,
  shareOf,
  sortRows,
  totalAmount,
} from "./categoryRows";

function category(
  id: string,
  name: string,
  parent_id?: string,
  type: "expense" | "income" = "expense",
): Category {
  return { id, type, name, icon: "coins", parent_id, created_at: "", updated_at: null };
}

const CATEGORIES = [category("c1", "Продукты"), category("c2", "Кафе")];

function row(id: string, name: string, amount: string): CategoryRow {
  return { id, name, icon: undefined, amount };
}

describe("buildCategoryGroups", () => {
  it("отбрасывает деревья с нулевыми расходами", () => {
    const rows = buildCategoryGroups(
      [
        { group_key: "c1", income: "0", expense: "150.00" },
        { group_key: "c2", income: "0", expense: "0.00" },
      ],
      CATEGORIES,
    );

    expect(rows).toEqual([
      { id: "c1", name: "Продукты", icon: "coins", amount: "150.00", descendants: [] },
    ]);
  });

  it("неизвестная категория получает прочерк вместо названия", () => {
    const rows = buildCategoryGroups(
      [{ group_key: "zz", income: "0", expense: "5.00" }],
      CATEGORIES,
    );

    expect(rows[0]?.name).toBe("…");
  });

  it("показывает корень без собственной корзины и точный итог без повторного счёта", () => {
    const categories = [
      category("c1", "Продукты"),
      category("c2", "Овощи", "c1"),
      category("c3", "Томаты", "c2"),
      category("c4", "Кафе"),
    ];
    const groups = buildCategoryGroups(
      [
        { group_key: "c4", income: "0", expense: "0.29" },
        { group_key: "c3", income: "0", expense: "0.2" },
        { group_key: "c2", income: "0", expense: "0.10" },
      ],
      categories,
    );

    expect(sortRows(groups, "desc").map(({ id }) => id)).toEqual(["c1", "c4"]);
    expect(sortRows(groups, "asc").map(({ id }) => id)).toEqual(["c4", "c1"]);
    expect(groups[0]).toMatchObject({
      amount: "0.30",
      descendants: [
        { path: ["Продукты", "Овощи"], amount: "0.10" },
        { path: ["Продукты", "Овощи", "Томаты"], amount: "0.2" },
      ],
    });
    expect(totalAmount(groups)).toBe("0.59");
  });

  it("для направления income читает поле bucket.income и группирует доходные категории", () => {
    const incomeCategories = [
      category("i1", "Работа", undefined, "income"),
      category("i2", "Премия", "i1", "income"),
      category("i3", "Подарки", undefined, "income"),
    ];
    const groups = buildCategoryGroups(
      [
        { group_key: "i1", income: "1000.00", expense: "0" },
        { group_key: "i2", income: "250.50", expense: "0" },
        { group_key: "i3", income: "0", expense: "500.00" },
      ],
      incomeCategories,
      "income",
    );

    expect(groups).toEqual([
      {
        id: "i1",
        name: "Работа",
        icon: "coins",
        amount: "1250.50",
        descendants: [
          {
            id: "i2",
            name: "Премия",
            icon: "coins",
            amount: "250.50",
            path: ["Работа", "Премия"],
          },
        ],
      },
    ]);
  });
});

describe("sortRows", () => {
  const rows = [row("a", "А", "10"), row("b", "Б", "30"), row("c", "В", "20")];

  it("по убыванию и по возрастанию суммы", () => {
    expect(sortRows(rows, "desc").map((r) => r.id)).toEqual(["b", "c", "a"]);
    expect(sortRows(rows, "asc").map((r) => r.id)).toEqual(["a", "c", "b"]);
  });

  it("не изменяет исходный массив; равные суммы — по названию", () => {
    const equal = [row("b", "Б", "10"), row("a", "А", "10")];

    expect(sortRows(equal, "desc").map((r) => r.id)).toEqual(["a", "b"]);
    expect(equal.map((r) => r.id)).toEqual(["b", "a"]);
  });

  it("сохраняет дробную точность при сравнении больших сумм", () => {
    const amounts = [
      row("a", "А", "1234567890123456.00000001"),
      row("b", "Б", "1234567890123456.00000002"),
    ];

    expect(sortRows(amounts, "desc").map((r) => r.id)).toEqual(["b", "a"]);
  });
});

describe("totalAmount и shareOf", () => {
  it("итог — точная сумма строк, доля — процент от итога", () => {
    const rows = [row("a", "А", "0.10"), row("b", "Б", "0.30")];

    expect(totalAmount(rows)).toBe("0.40");
    expect(shareOf(rows[0]!, "0.40")).toBeCloseTo(25);
  });

  it("при нулевом итоге доля — 0", () => {
    expect(shareOf(row("a", "А", "0"), "0")).toBe(0);
  });
});

describe("foldRows", () => {
  it("не больше limit строк остаются как есть, по убыванию", () => {
    const folded = foldRows([row("a", "А", "1"), row("b", "Б", "2")], 3);
    expect(folded.map((r) => r.id)).toEqual(["b", "a"]);
    expect(folded.every((r) => r.foldedRootIds === undefined)).toBe(true);
  });

  it("лишние категории сворачиваются в «Прочие» с суммой остатка и foldedRootIds", () => {
    const rows = [
      row("a", "А", "40"),
      row("b", "Б", "30"),
      row("c", "В", "20"),
      row("d", "Г", "10"),
    ];

    const folded = foldRows(rows, 2);

    expect(folded.map((r) => [r.name, r.amount])).toEqual([
      ["А", "40"],
      ["Б", "30"],
      ["Прочие", "30"],
    ]);
    expect(folded[0]?.foldedRootIds).toBeUndefined();
    expect(folded[2]?.foldedRootIds).toEqual(["c", "d"]);
  });
});
