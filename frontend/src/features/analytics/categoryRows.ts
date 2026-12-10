import type { Category } from "@/features/categories/Category";
import { categoryTreeRows } from "@/features/categories/categoryTree";
import type { AnalyticsBucket, AnalyticsDirection } from "./Analytics";
import { sumAmounts } from "./sumAmounts";

export interface CategoryRow {
  id: string;
  name: string;
  icon: string | undefined;
  amount: string;
}

export interface CategoryGroup extends CategoryRow {
  descendants: CategoryDescendant[];
}

export interface CategoryDescendant extends CategoryRow {
  path: string[];
}

export interface FoldedCategoryRow extends CategoryRow {
  foldedRootIds?: string[];
}

export type SortDirection = "desc" | "asc";

function bucketAmount(bucket: AnalyticsBucket, direction: AnalyticsDirection): string {
  return direction === "income" ? bucket.income : bucket.expense;
}

export function buildCategoryGroups(
  buckets: AnalyticsBucket[],
  categories: Category[],
  direction: AnalyticsDirection = "expense",
): CategoryGroup[] {
  const amounts = new Map(
    buckets
      .map((bucket) => [bucket.group_key, bucketAmount(bucket, direction)] as const)
      .filter(([, amount]) => Number(amount) > 0),
  );
  const groups: CategoryGroup[] = [];
  let root: CategoryGroup | undefined;

  for (const { category, depth, path } of categoryTreeRows(categories)) {
    const amount = amounts.get(category.id);
    amounts.delete(category.id);
    if (depth === 0) {
      root = {
        id: category.id,
        name: category.name,
        icon: category.icon,
        amount: amount ?? "0",
        descendants: [],
      };
      groups.push(root);
    } else if (amount) {
      root?.descendants.push({
        id: category.id,
        name: category.name,
        icon: category.icon,
        amount,
        path,
      });
    }
  }

  for (const group of groups) {
    group.amount = sumAmounts([group.amount, ...group.descendants.map((row) => row.amount)]);
  }

  for (const [id, amount] of amounts) {
    groups.push({ id, name: "…", icon: undefined, amount, descendants: [] });
  }

  return groups.filter((group) => Number(group.amount) > 0);
}

export function sortRows<T extends CategoryRow>(rows: T[], direction: SortDirection): T[] {
  const sign = direction === "desc" ? -1 : 1;
  return [...rows].sort(
    (a, b) =>
      sign * Math.sign(Number(sumAmounts([a.amount, `-${b.amount}`]))) ||
      a.name.localeCompare(b.name),
  );
}

export function totalAmount(rows: CategoryRow[]): string {
  return sumAmounts(rows.map((row) => row.amount));
}

/** Доля строки в итоге, 0..100 — только для отображения и геометрии диаграммы. */
export function shareOf(row: CategoryRow, total: string): number {
  const totalNumber = Number(total);
  return totalNumber > 0 ? (Number(row.amount) / totalNumber) * 100 : 0;
}

export const OTHER_ROW_ID = "other";

/** Для диаграммы: крупнейшие `limit` категорий остаются, остальные сворачиваются в «Прочие». */
export function foldRows(rows: CategoryRow[], limit: number): FoldedCategoryRow[] {
  const sorted = sortRows(rows, "desc");
  if (sorted.length <= limit) return sorted;
  const rest = sorted.slice(limit);
  return [
    ...sorted.slice(0, limit),
    {
      id: OTHER_ROW_ID,
      name: "Прочие",
      icon: undefined,
      amount: sumAmounts(rest.map((r) => r.amount)),
      foldedRootIds: rest.map((r) => r.id),
    },
  ];
}
