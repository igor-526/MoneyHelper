import { formatAmount } from "@/lib/moneyInput";

export function isPositiveAmount(amount: string, places: number): boolean {
  if (!/^\d+(\.\d*)?$/.test(amount) || !/[1-9]/.test(amount)) return false;
  const [integer = "", fraction = ""] = amount.split(".");
  return integer.replace(/^0+/, "").length <= 16 && fraction.length <= places;
}

export function amountToUnits(amount: string, places: number): bigint {
  if (!isPositiveAmount(amount, places)) return 0n;
  const [integer = "", fraction = ""] = amount.split(".");
  return BigInt(integer) * 10n ** BigInt(places) + BigInt(fraction.padEnd(places, "0"));
}

export function unitsToAmount(units: bigint, places: number): string {
  const scale = 10n ** BigInt(places);
  const absolute = units < 0n ? -units : units;
  const integer = absolute / scale;
  const sign = units < 0n ? "-" : "";
  if (!places) return `${sign}${integer}`;
  const fraction = (absolute % scale).toString().padStart(places, "0");
  return formatAmount(`${sign}${integer}.${fraction}`, Math.min(2, places));
}
