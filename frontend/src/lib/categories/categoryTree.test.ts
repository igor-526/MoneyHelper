import { expect, it } from "vitest";
import type { Category } from "@/types/api/categories";
import { categoryOptions, categoryParentOptions, categoryTreeRows } from "./categoryTree";

function category(id: string, name: string, parent_id?: string): Category {
  return { id, name, parent_id, type: "expense", icon: "wallet", created_at: "", updated_at: null };
}

const categories = [
  category("c", "Овощи", "b"),
  category("b", "Продукты", "a"),
  category("a", "Еда"),
  category("d", "Транспорт"),
];

it("строит порядок и путь для трёх уровней", () => {
  expect(categoryTreeRows(categories).map(({ category, depth }) => [category.id, depth])).toEqual([
    ["a", 0],
    ["b", 1],
    ["c", 2],
    ["d", 0],
  ]);
  expect(categoryOptions(categories)[2]).toEqual({
    value: "c",
    label: "Еда / Продукты / Овощи",
    depth: 2,
  });
});

it("исключает из выбора родителя редактируемый узел и его потомков", () => {
  expect(categoryParentOptions(categories, "b").map(({ value }) => value)).toEqual(["a", "d"]);
});
