import { expect, it } from "vitest";
import {
  RECENT_PRODUCT_GROUPS_KEY,
  readRecentProductGroups,
  rememberRecentProductGroups,
} from "./recentGroups";

it("помнит последние группы и поднимает повторно выбранную", () => {
  rememberRecentProductGroups([{ id: "a", name: "Альфа" }]);
  rememberRecentProductGroups([
    { id: "b", name: "Бета" },
    { id: "a", name: "Альфа" },
  ]);
  expect(readRecentProductGroups()).toEqual([
    { id: "b", name: "Бета" },
    { id: "a", name: "Альфа" },
  ]);
  expect(window.localStorage.getItem(RECENT_PRODUCT_GROUPS_KEY)).toContain("Бета");
});

it("игнорирует повреждённое хранилище", () => {
  window.localStorage.setItem(RECENT_PRODUCT_GROUPS_KEY, "{");
  expect(readRecentProductGroups()).toEqual([]);
});
