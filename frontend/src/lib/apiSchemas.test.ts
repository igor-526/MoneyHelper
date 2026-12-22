import { describe, expect, it } from "vitest";
import { ApiError } from "@/api/ApiError";
import {
  dateTimeSchema,
  emptySchema,
  idSchema,
  moneySchema,
  pageSchema,
  parseResponse,
  rateSchema,
} from "./apiSchemas";

describe("контракт ответов API", () => {
  it("сохраняет точность строковых сумм и курсов", () => {
    expect(parseResponse(moneySchema, "1234567890123456.12345678")).toBe(
      "1234567890123456.12345678",
    );
    expect(parseResponse(rateSchema, "0.0000000001")).toBe("0.0000000001");
  });

  it("не приводит числа, пустые идентификаторы и некорректные даты", () => {
    expect(() => parseResponse(moneySchema, 1.25)).toThrow(ApiError);
    expect(() => parseResponse(rateSchema, "NaN")).toThrow(ApiError);
    expect(() => parseResponse(idSchema, " ")).toThrow(ApiError);
    expect(() => parseResponse(dateTimeSchema, "2026-02-30T00:00:00Z")).toThrow(ApiError);
    expect(() => parseResponse(emptySchema, null)).toThrow(ApiError);
  });

  it("отклоняет целую страницу при ошибке элемента или пагинации", () => {
    const schema = pageSchema(idSchema);
    const page = { items: ["id"], total: 1, limit: 20, offset: 0 };
    for (const patch of [{ items: ["id", null] }, { total: -1 }, { offset: 0.5 }, { limit: 0 }]) {
      expect(() => parseResponse(schema, { ...page, ...patch })).toThrow(ApiError);
    }
  });
});
