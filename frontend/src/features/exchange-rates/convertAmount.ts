const DISPLAY_PLACES = 5;
const DISPLAY_SCALE = 10n ** BigInt(DISPLAY_PLACES);

function parseDecimal(value: string) {
  if (!/^[+-]?(?:\d+(?:[.,]\d*)?|[.,]\d+)$/.test(value)) return null;
  const fraction = value.split(/[.,]/)[1] ?? "";
  return {
    units: BigInt(value.replace(/[.,]/, "")),
    scale: 10n ** BigInt(fraction.length),
  };
}

function formatDecimal(units: bigint, scale: bigint): string {
  const absolute = units < 0n ? -units : units;
  const integral = absolute / scale;
  const fractional = String(absolute % scale)
    .padStart(String(scale).length - 1, "0")
    .replace(/0+$/, "");
  const sign = units < 0n ? "-" : "";
  return fractional ? `${sign}${integral}.${fractional}` : `${sign}${integral}`;
}

export function multiplyAmounts(left: string, right: string): string | null {
  const first = parseDecimal(left);
  const second = parseDecimal(right);
  if (!first || !second || first.units <= 0n || second.units <= 0n) return null;

  return formatDecimal(first.units * second.units, first.scale * second.scale);
}

export function convertAmount(amount: string, sourceAmount: string, targetAmount: string): string {
  const input = parseDecimal(amount);
  const source = parseDecimal(sourceAmount);
  const target = parseDecimal(targetAmount);
  if (!input || !source || !target || source.units <= 0n || target.units <= 0n) return "";

  const negative = input.units < 0n;
  const absolute = negative ? -input.units : input.units;
  const numerator = absolute * target.units * source.scale * DISPLAY_SCALE;
  const denominator = input.scale * target.scale * source.units;
  const rounded = (numerator * 2n + denominator) / (denominator * 2n);
  return formatDecimal(negative ? -rounded : rounded, DISPLAY_SCALE);
}
