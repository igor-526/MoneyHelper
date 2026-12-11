import dayjs from "dayjs";
import { describe, expect, it } from "vitest";
import type { Category } from "@/features/categories/Category";
import {
  buildTransactionsUrl,
  collectBranchCategoryIds,
  resolveDrilldownCategoryIds,
} from "./analyticsNavigation";

function category(id: string, name: string, parent_id?: string): Category {
  return { id, type: "expense", name, icon: "coins", parent_id, created_at: "", updated_at: null };
}

const TREE: Category[] = [
  category("food", "Еда"),
  category("cafe", "Кафе", "food"),
  category("groceries", "Продукты", "food"),
  category("tomatoes", "Томаты", "groceries"),
  category("other1", "Прочее 1"),
  category("other1_child", "Подкатегория", "other1"),
  category("other2", "Прочее 2"),
];

describe("collectBranchCategoryIds", () => {
  it("собирает корень и всех потомков любой глубины без дублей", () => {
    expect(collectBranchCategoryIds(["food", "food"], TREE)).toEqual([
      "food",
      "cafe",
      "groceries",
      "tomatoes",
    ]);
  });

  it("сохраняет неизвестный id корня (если категория не найдена в справочнике)", () => {
    expect(collectBranchCategoryIds(["unknown"], TREE)).toEqual(["unknown"]);
  });
});

describe("resolveDrilldownCategoryIds", () => {
  it("для дочерней категории возвращает её id", () => {
    expect(resolveDrilldownCategoryIds({ kind: "descendant", id: "cafe" }, TREE)).toEqual(["cafe"]);
  });

  it("для корня без активного фильтра возвращает корень и всех его потомков", () => {
    expect(resolveDrilldownCategoryIds({ kind: "root", id: "food" }, TREE)).toEqual([
      "food",
      "cafe",
      "groceries",
      "tomatoes",
    ]);
  });

  it("для корня с активным фильтром категорий оставляет только пересечение", () => {
    expect(
      resolveDrilldownCategoryIds({ kind: "root", id: "food" }, TREE, ["food", "cafe", "other2"]),
    ).toEqual(["food", "cafe"]);
  });

  it("для «Прочих» объединяет все свёрнутые корни и их потомков", () => {
    expect(
      resolveDrilldownCategoryIds({ kind: "other", rootIds: ["other1", "other2"] }, TREE),
    ).toEqual(["other1", "other1_child", "other2"]);
  });

  it("для «Прочих» учитывает пересечение с активным фильтром категорий", () => {
    expect(
      resolveDrilldownCategoryIds({ kind: "other", rootIds: ["other1", "other2"] }, TREE, [
        "other1_child",
        "food",
      ]),
    ).toEqual(["other1_child"]);
  });
});

describe("buildTransactionsUrl", () => {
  it("формирует URL для расхода с периодом и кошельками без includeExcluded", () => {
    const url = buildTransactionsUrl({
      direction: "expense",
      categoryIds: ["cafe"],
      walletIds: ["w1", "w2"],
      dateRange: [dayjs("2026-12-01"), dayjs("2026-12-10")],
    });
    const parsed = new URL(url, "http://test");
    expect(parsed.pathname).toBe("/transactions");
    expect(parsed.searchParams.get("tab")).toBe("expense");
    expect(parsed.searchParams.get("category_ids")).toBe("cafe");
    expect(parsed.searchParams.get("wallet_ids")).toBe("w1,w2");
    expect(parsed.searchParams.get("date_from")).toBe("2026-12-01");
    expect(parsed.searchParams.get("date_to")).toBe("2026-12-10");
    expect(parsed.searchParams.has("include_excluded")).toBe(false);
  });

  it("формирует URL для дохода без диапазона дат и без кошельков", () => {
    const url = buildTransactionsUrl({
      direction: "income",
      categoryIds: ["other1", "other1_child", "other2"],
      walletIds: undefined,
      dateRange: null,
    });
    const parsed = new URL(url, "http://test");
    expect(parsed.pathname).toBe("/transactions");
    expect(parsed.searchParams.get("tab")).toBe("topup");
    expect(parsed.searchParams.get("category_ids")).toBe("other1,other1_child,other2");
    expect(parsed.searchParams.has("wallet_ids")).toBe(false);
    expect(parsed.searchParams.has("date_from")).toBe(false);
    expect(parsed.searchParams.has("date_to")).toBe(false);
  });

  it("сохраняет пустой выбор кошельков как wallet_ids=''", () => {
    const url = buildTransactionsUrl({
      direction: "expense",
      categoryIds: ["cafe"],
      walletIds: [],
      dateRange: null,
    });
    const parsed = new URL(url, "http://test");
    expect(parsed.searchParams.get("wallet_ids")).toBe("");
  });

  it("передаёт tags и untagged при переходе из аналитики в операции", () => {
    const url = buildTransactionsUrl({
      direction: "expense",
      categoryIds: ["cafe"],
      walletIds: ["w1", "w2"],
      tags: ["кафе"],
      untagged: true,
      dateRange: [dayjs("2026-12-01"), dayjs("2026-12-10")],
    });
    const parsed = new URL(url, "http://test");
    expect(parsed.searchParams.get("tags")).toBe("кафе");
    expect(parsed.searchParams.get("untagged")).toBe("true");

    const emptyTagsUrl = buildTransactionsUrl({
      direction: "income",
      categoryIds: ["other1"],
      tags: [],
      untagged: false,
      dateRange: null,
    });
    const parsedEmpty = new URL(emptyTagsUrl, "http://test");
    expect(parsedEmpty.searchParams.get("tags")).toBe("");
    expect(parsedEmpty.searchParams.has("untagged")).toBe(false);
  });
});
