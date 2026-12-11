import dayjs from "dayjs";
import { describe, expect, it } from "vitest";
import {
  countActiveFilters,
  EMPTY_OPERATION_FILTERS,
  hasUrlFilterParams,
  parseOperationFiltersFromUrl,
} from "./operationFilters";

describe("countActiveFilters", () => {
  it("пустые фильтры — 0", () => {
    expect(countActiveFilters(EMPTY_OPERATION_FILTERS)).toBe(0);
  });

  it("считает каждый заданный фильтр", () => {
    expect(
      countActiveFilters({
        walletIds: ["w1"],
        categoryIds: undefined,
        dateRange: [dayjs("2026-01-01"), dayjs("2026-01-31")],
      }),
    ).toBe(2);
    expect(countActiveFilters({ walletIds: ["w1"], categoryIds: ["c1"], dateRange: null })).toBe(2);
    expect(countActiveFilters({ walletIds: [], categoryIds: [], dateRange: null })).toBe(2);
    expect(countActiveFilters({ tags: ["кафе"], dateRange: null })).toBe(1);
    expect(countActiveFilters({ untagged: true, dateRange: null })).toBe(1);
    expect(countActiveFilters({ tags: [], untagged: false, dateRange: null })).toBe(1);
    expect(
      countActiveFilters({
        walletIds: ["w1"],
        categoryIds: ["c1"],
        tags: ["кафе"],
        untagged: true,
        dateRange: [dayjs("2026-01-01"), dayjs("2026-01-31")],
      }),
    ).toBe(4);
  });
});

describe("hasUrlFilterParams", () => {
  it("возвращает true только при наличии параметров фильтров в URL", () => {
    expect(hasUrlFilterParams(new URLSearchParams("tab=expense"))).toBe(false);
    expect(hasUrlFilterParams(new URLSearchParams("tab=expense&category_ids=c1"))).toBe(true);
    expect(hasUrlFilterParams(new URLSearchParams("wallet_ids="))).toBe(true);
    expect(hasUrlFilterParams(new URLSearchParams("date_from=2026-12-01"))).toBe(true);
    expect(hasUrlFilterParams(new URLSearchParams("tags=кафе"))).toBe(true);
    expect(hasUrlFilterParams(new URLSearchParams("tags="))).toBe(true);
    expect(hasUrlFilterParams(new URLSearchParams("untagged=true"))).toBe(true);
  });
});

describe("parseOperationFiltersFromUrl", () => {
  it("парсит списки id и валидный диапазон дат", () => {
    const parsed = parseOperationFiltersFromUrl(
      new URLSearchParams(
        "tab=expense&category_ids=c1,c2&wallet_ids=w1&date_from=2026-12-01&date_to=2026-12-10",
      ),
    );
    expect(parsed.categoryIds).toEqual(["c1", "c2"]);
    expect(parsed.walletIds).toEqual(["w1"]);
    expect(parsed.dateRange?.[0].format("YYYY-MM-DD")).toBe("2026-12-01");
    expect(parsed.dateRange?.[1].format("YYYY-MM-DD")).toBe("2026-12-10");
  });

  it("пустая строка в category_ids или wallet_ids даёт пустой массив [], а отсутствие — undefined", () => {
    const parsed = parseOperationFiltersFromUrl(new URLSearchParams("category_ids=&wallet_ids="));
    expect(parsed).toEqual({ categoryIds: [], walletIds: [], dateRange: null });

    const empty = parseOperationFiltersFromUrl(new URLSearchParams("tab=topup"));
    expect(empty).toEqual(EMPTY_OPERATION_FILTERS);
  });

  it("игнорирует неполные, невалидные, несуществующие календарные и перевёрнутые даты", () => {
    expect(
      parseOperationFiltersFromUrl(new URLSearchParams("date_from=2026-12-01")).dateRange,
    ).toBeNull();
    expect(
      parseOperationFiltersFromUrl(new URLSearchParams("date_from=not-a-date&date_to=2026-12-10"))
        .dateRange,
    ).toBeNull();
    expect(
      parseOperationFiltersFromUrl(new URLSearchParams("date_from=2026-02-31&date_to=2026-03-05"))
        .dateRange,
    ).toBeNull();
    expect(
      parseOperationFiltersFromUrl(new URLSearchParams("date_from=2026-12-10&date_to=2026-12-01"))
        .dateRange,
    ).toBeNull();
  });

  it("парсит параметры тегов tags и untagged из URL", () => {
    expect(
      parseOperationFiltersFromUrl(new URLSearchParams("tags=Кафе,такси&untagged=true")),
    ).toEqual({
      tags: ["кафе", "такси"],
      untagged: true,
      dateRange: null,
    });
    expect(parseOperationFiltersFromUrl(new URLSearchParams("untagged=true"))).toEqual({
      untagged: true,
      dateRange: null,
    });
    expect(parseOperationFiltersFromUrl(new URLSearchParams("tags="))).toEqual({
      tags: [],
      dateRange: null,
    });
  });
});
