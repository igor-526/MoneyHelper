import { expect, it } from "vitest";
import { nextOffset } from "./keys";

it("считает смещение следующей страницы и останавливается на пустой", () => {
  expect(nextOffset([{ items: [1, 2], total: 5 }])).toBe(2);
  expect(nextOffset([{ items: [1, 2], total: 2 }])).toBeUndefined();
  expect(nextOffset([{ items: [], total: 5 }])).toBeUndefined();
});
