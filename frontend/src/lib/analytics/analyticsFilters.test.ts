import { describe, expect, it } from "vitest";
import {
  countAnalyticsFilters,
  EMPTY_ANALYTICS_FILTERS,
  hasProductFilter,
} from "./analyticsFilters";

describe("countAnalyticsFilters", () => {
  it("пустые фильтры — 0", () => {
    expect(countAnalyticsFilters(EMPTY_ANALYTICS_FILTERS)).toBe(0);
  });

  it("считает только заданные фильтры, включая пустой выбор []", () => {
    expect(countAnalyticsFilters({ walletIds: ["w1"] })).toBe(1);
    expect(countAnalyticsFilters({ categoryIds: [] })).toBe(1);
    expect(countAnalyticsFilters({ walletIds: [], categoryIds: [] })).toBe(2);
    expect(countAnalyticsFilters({ walletIds: ["w1", "w2"], categoryIds: ["c2"] })).toBe(2);
    expect(countAnalyticsFilters({ tags: ["кафе"] })).toBe(1);
    expect(countAnalyticsFilters({ untagged: true })).toBe(1);
    expect(countAnalyticsFilters({ tags: [], untagged: false })).toBe(1);
    expect(
      countAnalyticsFilters({
        walletIds: ["w1"],
        categoryIds: ["c2"],
        tags: ["кафе"],
        untagged: true,
      }),
    ).toBe(3);
  });

  it("считает товары одним фильтром только когда это разрешено", () => {
    const filters = { productIds: ["p1", "p2"], productGroupIds: ["g1"] };
    expect(hasProductFilter(filters)).toBe(true);
    expect(countAnalyticsFilters(filters)).toBe(0);
    expect(countAnalyticsFilters(filters, { includeProducts: true })).toBe(1);
    expect(
      countAnalyticsFilters({ walletIds: ["w1"], ...filters }, { includeProducts: true }),
    ).toBe(2);
  });
});
