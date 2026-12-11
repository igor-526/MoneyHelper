/**
 * Специальное значение опции «Без тега» в `FilterMultiSelect`.
 * Символ `#` запрещён в пользовательских тегах, поэтому коллизия исключена.
 */
export const UNTAGGED_FILTER_VALUE = "#untagged";
export const UNTAGGED_OPTION_LABEL = "Без тега";

export interface TagFilterValue {
  tags?: string[];
  untagged?: boolean;
}

export interface TagQueryParams {
  tags?: string;
  untagged?: boolean;
}

/** Опции мультиселекта «Теги»: фактические теги и «Без тега» последним пунктом. */
export function buildTagFilterOptions(
  availableTags: readonly string[],
): { value: string; label: string }[] {
  return [
    ...availableTags.map((tag) => ({ value: tag, label: tag })),
    { value: UNTAGGED_FILTER_VALUE, label: UNTAGGED_OPTION_LABEL },
  ];
}

export function hasActiveTagFilter(filter: TagFilterValue): boolean {
  return filter.tags !== undefined || filter.untagged === true;
}

/** Преобразует состояние тегового фильтра в значение для `FilterMultiSelect`. */
export function toTagSelectValue(filter: TagFilterValue): string[] | undefined {
  if (!hasActiveTagFilter(filter)) return undefined;
  const result = [...(filter.tags ?? [])];
  if (filter.untagged) result.push(UNTAGGED_FILTER_VALUE);
  return result;
}

/** Преобразует выбор из `FilterMultiSelect` в состояние тегового фильтра. */
export function fromTagSelectValue(selected: readonly string[]): TagFilterValue {
  if (selected.length === 0) return {};
  const untagged = selected.includes(UNTAGGED_FILTER_VALUE);
  const tags = selected.filter((item) => item !== UNTAGGED_FILTER_VALUE);
  if (untagged) {
    return tags.length > 0 ? { tags, untagged: true } : { untagged: true };
  }
  return { tags, untagged: false };
}

/** Сериализует теговый фильтр в query-параметры API (`tags` и `untagged`). */
export function toTagQueryParams(filter: TagFilterValue): TagQueryParams {
  if (!hasActiveTagFilter(filter)) return {};
  if (filter.untagged) {
    return filter.tags && filter.tags.length > 0
      ? { tags: filter.tags.join(","), untagged: true }
      : { untagged: true };
  }
  return { tags: (filter.tags ?? []).join(",") };
}

/** Разбирает `tags` и `untagged` из query-параметров URL. */
export function parseTagFilterFromUrl(searchParams: URLSearchParams): TagFilterValue {
  const rawTags = searchParams.get("tags");
  const untagged = searchParams.get("untagged") === "true";

  if (rawTags === null) {
    return untagged ? { untagged: true } : {};
  }

  if (rawTags === "") {
    return untagged ? { untagged: true } : { tags: [], untagged: false };
  }

  const seen = new Set<string>();
  const tags: string[] = [];
  for (const part of rawTags.split(",")) {
    const normalized = part.trim().toLowerCase();
    if (!normalized || seen.has(normalized)) continue;
    seen.add(normalized);
    tags.push(normalized);
  }

  if (untagged) {
    return tags.length > 0 ? { tags, untagged: true } : { untagged: true };
  }
  return { tags, untagged: false };
}
