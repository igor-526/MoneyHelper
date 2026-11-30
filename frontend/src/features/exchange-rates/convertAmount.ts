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
  const integral = rounded / DISPLAY_SCALE;
  const fractional = String(rounded % DISPLAY_SCALE)
    .padStart(DISPLAY_PLACES, "0")
    .replace(/0+$/, "");
  const sign = negative && rounded !== 0n ? "-" : "";
  return fractional ? `${sign}${integral}.${fractional}` : `${sign}${integral}`;
}
