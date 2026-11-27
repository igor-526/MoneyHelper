import { expect, it } from "vitest";
import { formatStatisticUnits } from "./formatStatistic";

it.each([
  [100000000000n, 10, 1n, "10"],
  [4101n, 3, 1n, "4.1"],
  [4125n, 3, 1n, "4.13"],
  [-4125n, 3, 1n, "-4.13"],
  [-1n, 3, 1n, "0"],
  [9999999999999999995n, 3, 1n, "10000000000000000"],
  [1n, 0, 3n, "0.33"],
  [100999999999n, 10, 2n, "5.05"],
  [246899n, 4, 2n, "12.34"],
])("округляет %s с масштабом %s и делителем %s", (units, scale, count, expected) => {
  expect(formatStatisticUnits(units, scale, count)).toBe(expected);
});
