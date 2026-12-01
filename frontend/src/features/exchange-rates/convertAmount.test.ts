import { describe, expect, it } from "vitest";
import { convertAmount, multiplyAmounts } from "./convertAmount";

describe("convertAmount", () => {
  it.each([
    ["1", "3.00000000", "1.00000000", "0.33333"],
    ["3", "3", "1", "1"],
    ["0,000005", "1", "1", "0.00001"],
    ["-0.000005", "1", "1", "-0.00001"],
    ["0.999995", "1", "1", "1"],
    ["9007199254740993", "1", "1", "9007199254740993"],
    [",05", "0.02", "0.004", "0.01"],
    ["0", "4", "9", "0"],
    ["", "1", "2", ""],
    ["1,2.3", "1", "2", ""],
  ])("преобразует %s при отношении %s к %s в %s", (input, source, target, result) => {
    expect(convertAmount(input, source, target)).toBe(result);
  });
});

describe("multiplyAmounts", () => {
  it("не округляет произведение даже за пределами точности Number", () => {
    expect(multiplyAmounts("9007199254740993.00000001", "0.0000000001")).toBe(
      "900719.925474099300000001",
    );
  });
});
