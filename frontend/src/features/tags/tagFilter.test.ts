import { describe, expect, it } from "vitest";
import {
  buildTagFilterOptions,
  fromTagSelectValue,
  hasActiveTagFilter,
  parseTagFilterFromUrl,
  toTagQueryParams,
  toTagSelectValue,
  UNTAGGED_FILTER_VALUE,
  UNTAGGED_OPTION_LABEL,
} from "./tagFilter";

describe("tagFilter", () => {
  it("buildTagFilterOptions добавляет «Без тега» последним пунктом", () => {
    expect(buildTagFilterOptions(["кафе", "такси"])).toEqual([
      { value: "кафе", label: "кафе" },
      { value: "такси", label: "такси" },
      { value: UNTAGGED_FILTER_VALUE, label: UNTAGGED_OPTION_LABEL },
    ]);
    expect(buildTagFilterOptions([])).toEqual([
      { value: UNTAGGED_FILTER_VALUE, label: UNTAGGED_OPTION_LABEL },
    ]);
  });

  it("hasActiveTagFilter и toTagSelectValue покрывают все 5 состояний", () => {
    expect(hasActiveTagFilter({})).toBe(false);
    expect(toTagSelectValue({})).toBeUndefined();

    expect(hasActiveTagFilter({ tags: ["кафе"], untagged: false })).toBe(true);
    expect(toTagSelectValue({ tags: ["кафе"], untagged: false })).toEqual(["кафе"]);

    expect(hasActiveTagFilter({ untagged: true })).toBe(true);
    expect(toTagSelectValue({ untagged: true })).toEqual([UNTAGGED_FILTER_VALUE]);

    expect(hasActiveTagFilter({ tags: ["кафе"], untagged: true })).toBe(true);
    expect(toTagSelectValue({ tags: ["кафе"], untagged: true })).toEqual([
      "кафе",
      UNTAGGED_FILTER_VALUE,
    ]);

    expect(hasActiveTagFilter({ tags: [], untagged: false })).toBe(true);
    expect(toTagSelectValue({ tags: [], untagged: false })).toEqual([]);
  });

  it("fromTagSelectValue разделяет обычные теги и «Без тега»", () => {
    expect(fromTagSelectValue([UNTAGGED_FILTER_VALUE])).toEqual({ untagged: true });
    expect(fromTagSelectValue(["кафе", UNTAGGED_FILTER_VALUE])).toEqual({
      tags: ["кафе"],
      untagged: true,
    });
    expect(fromTagSelectValue(["кафе", "такси"])).toEqual({
      tags: ["кафе", "такси"],
      untagged: false,
    });
    expect(fromTagSelectValue([])).toEqual({ tags: [], untagged: false });
  });

  it("toTagQueryParams формирует query-параметры API для всех 5 состояний", () => {
    expect(toTagQueryParams({})).toEqual({});
    expect(toTagQueryParams({ tags: ["кафе", "такси"] })).toEqual({ tags: "кафе,такси" });
    expect(toTagQueryParams({ untagged: true })).toEqual({ untagged: true });
    expect(toTagQueryParams({ tags: [], untagged: true })).toEqual({ untagged: true });
    expect(toTagQueryParams({ tags: ["кафе"], untagged: true })).toEqual({
      tags: "кафе",
      untagged: true,
    });
    expect(toTagQueryParams({ tags: [], untagged: false })).toEqual({ tags: "" });
  });

  it("parseTagFilterFromUrl разбирает tags и untagged из URL", () => {
    expect(parseTagFilterFromUrl(new URLSearchParams(""))).toEqual({});
    expect(parseTagFilterFromUrl(new URLSearchParams("untagged=true"))).toEqual({
      untagged: true,
    });
    expect(parseTagFilterFromUrl(new URLSearchParams("tags="))).toEqual({
      tags: [],
      untagged: false,
    });
    expect(parseTagFilterFromUrl(new URLSearchParams("tags=&untagged=true"))).toEqual({
      untagged: true,
    });
    expect(parseTagFilterFromUrl(new URLSearchParams("tags=Кафе,такси,кафе"))).toEqual({
      tags: ["кафе", "такси"],
      untagged: false,
    });
    expect(parseTagFilterFromUrl(new URLSearchParams("tags=кафе,такси&untagged=true"))).toEqual({
      tags: ["кафе", "такси"],
      untagged: true,
    });
  });
});
