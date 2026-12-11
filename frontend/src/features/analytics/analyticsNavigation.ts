import type { Category } from "@/features/categories/Category";
import { toTagQueryParams } from "@/features/tags/tagFilter";
import type { DateRange } from "@/shared/ui";
import type { AnalyticsDirection } from "./Analytics";

export type CategoryDrilldownTarget =
  | { kind: "descendant"; id: string }
  | { kind: "root"; id: string }
  | { kind: "other"; rootIds: string[] };

export interface BuildTransactionsUrlParams {
  direction: AnalyticsDirection;
  categoryIds: string[];
  walletIds?: string[];
  tags?: string[];
  untagged?: boolean;
  dateRange: DateRange | null;
}

/** Собирает ID указанных корней и всех их потомков с защитой от дублей и циклов. */
export function collectBranchCategoryIds(
  rootIds: readonly string[],
  categories: readonly Category[],
): string[] {
  const childrenByParent = new Map<string, string[]>();
  for (const category of categories) {
    if (!category.parent_id) continue;
    const children = childrenByParent.get(category.parent_id) ?? [];
    children.push(category.id);
    childrenByParent.set(category.parent_id, children);
  }

  const result: string[] = [];
  const visited = new Set<string>();
  const visit = (id: string) => {
    if (visited.has(id)) return;
    visited.add(id);
    result.push(id);
    for (const childId of childrenByParent.get(id) ?? []) {
      visit(childId);
    }
  };

  for (const rootId of rootIds) {
    visit(rootId);
  }
  return result;
}

/** Вычисляет итоговый набор ID категорий для перехода в операции с учётом активного фильтра. */
export function resolveDrilldownCategoryIds(
  target: CategoryDrilldownTarget,
  categories: readonly Category[],
  activeCategoryIds?: readonly string[],
): string[] {
  const candidates =
    target.kind === "descendant"
      ? [target.id]
      : target.kind === "root"
        ? collectBranchCategoryIds([target.id], categories)
        : collectBranchCategoryIds(target.rootIds, categories);

  if (activeCategoryIds === undefined) return candidates;
  const allowed = new Set(activeCategoryIds);
  return candidates.filter((id) => allowed.has(id));
}

/** Собирает URL `/transactions?...` для быстрого перехода; флаг исключённых операций игнорируется. */
export function buildTransactionsUrl({
  direction,
  categoryIds,
  walletIds,
  tags,
  untagged,
  dateRange,
}: BuildTransactionsUrlParams): string {
  const params = new URLSearchParams();
  params.set("tab", direction === "income" ? "topup" : "expense");
  params.set("category_ids", categoryIds.join(","));
  if (walletIds !== undefined) {
    params.set("wallet_ids", walletIds.join(","));
  }
  const tagQuery = toTagQueryParams({ tags, untagged });
  if (tagQuery.tags !== undefined) {
    params.set("tags", tagQuery.tags);
  }
  if (tagQuery.untagged) {
    params.set("untagged", "true");
  }
  if (dateRange !== null) {
    params.set("date_from", dateRange[0].format("YYYY-MM-DD"));
    params.set("date_to", dateRange[1].format("YYYY-MM-DD"));
  }
  return `/transactions?${params.toString()}`;
}
