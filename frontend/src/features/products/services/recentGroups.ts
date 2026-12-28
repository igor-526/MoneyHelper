export const RECENT_PRODUCT_GROUPS_KEY = "moneyhelper.recentProductGroups";

const MAX_RECENT = 8;

/** Группа, в которую пользователь недавно добавлял элементы. Предпочтение интерфейса, не данные учёта. */
export interface RecentProductGroup {
  id: string;
  name: string;
}

function parseRecent(value: unknown): RecentProductGroup[] {
  if (!Array.isArray(value)) return [];
  return value.flatMap((item) => {
    if (typeof item !== "object" || item === null) return [];
    const record = item as Record<string, unknown>;
    if (typeof record.id !== "string" || typeof record.name !== "string" || !record.id) return [];
    return [{ id: record.id, name: record.name }];
  });
}

export function readRecentProductGroups(): RecentProductGroup[] {
  try {
    const raw = window.localStorage.getItem(RECENT_PRODUCT_GROUPS_KEY);
    if (!raw) return [];
    return parseRecent(JSON.parse(raw)).slice(0, MAX_RECENT);
  } catch {
    return [];
  }
}

export function rememberRecentProductGroups(groups: RecentProductGroup[]) {
  const incoming = groups.filter((group) => group.id && group.name);
  const previous = readRecentProductGroups().filter(
    (group) => !incoming.some((item) => item.id === group.id),
  );
  try {
    window.localStorage.setItem(
      RECENT_PRODUCT_GROUPS_KEY,
      JSON.stringify([...incoming, ...previous].slice(0, MAX_RECENT)),
    );
  } catch {
    // хранилище недоступно: недавние пропадут после перезагрузки, учёт от этого не зависит
  }
}
