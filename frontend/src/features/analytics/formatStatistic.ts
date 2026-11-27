const DISPLAY_SCALE = 2;

export function formatStatisticUnits(units: bigint, scale: number, count = 1n): string {
  const negative = units < 0n;
  const divisor = count * 10n ** BigInt(Math.max(0, scale - DISPLAY_SCALE));
  const numerator = (negative ? -units : units) * 10n ** BigInt(Math.max(0, DISPLAY_SCALE - scale));
  const rounded = (numerator + divisor / 2n) / divisor;
  const fraction = (rounded % 100n).toString().padStart(DISPLAY_SCALE, "0").replace(/0+$/, "");
  return `${negative && rounded > 0n ? "-" : ""}${rounded / 100n}${fraction ? `.${fraction}` : ""}`;
}
