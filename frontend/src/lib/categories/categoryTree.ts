import type { Category } from "@/types/api/categories";

interface CategoryTreeRow {
  category: Category;
  depth: number;
  path: string[];
}

export function categoryTreeRows(categories: Category[]): CategoryTreeRow[] {
  const ids = new Set(categories.map(({ id }) => id));
  const children = new Map<string | null, Category[]>();
  for (const category of categories) {
    const parentId = category.parent_id && ids.has(category.parent_id) ? category.parent_id : null;
    const siblings = children.get(parentId) ?? [];
    siblings.push(category);
    children.set(parentId, siblings);
  }

  const rows: CategoryTreeRow[] = [];
  const visited = new Set<string>();
  const visit = (category: Category, ancestors: string[]) => {
    if (visited.has(category.id)) return;
    visited.add(category.id);
    const path = [...ancestors, category.name];
    rows.push({ category, depth: ancestors.length, path });
    for (const child of children.get(category.id) ?? []) visit(child, path);
  };
  for (const root of children.get(null) ?? []) visit(root, []);
  for (const category of categories) visit(category, []);
  return rows;
}

export interface CategoryOption {
  value: string;
  label: string;
  depth: number;
}

function toOption({ category, path, depth }: CategoryTreeRow): CategoryOption {
  return { value: category.id, label: path.join(" / "), depth };
}

export function categoryOptions(categories: Category[]) {
  return categoryTreeRows(categories).map(toOption);
}

export function categoryParentOptions(categories: Category[], categoryId: string | undefined) {
  if (!categoryId) return categoryOptions(categories);
  const excluded = new Set([categoryId]);
  return categoryTreeRows(categories)
    .filter(({ category }) => {
      if (category.parent_id && excluded.has(category.parent_id)) excluded.add(category.id);
      return !excluded.has(category.id);
    })
    .map(toOption);
}
