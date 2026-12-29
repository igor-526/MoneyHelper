import type { ExpensePositionUnit } from "@/types/api/expensePositions";

export function positionUnitOptions(units: ExpensePositionUnit[], legacyValues: string[]) {
  const options = units.map(({ code, label, aliases }) => ({
    value: code,
    label: code,
    description: `${code} — ${label}`,
    search: [code, label, ...aliases].join(" "),
  }));
  const codes = new Set(units.map(({ code }) => code));
  for (const value of new Set(legacyValues)) {
    if (value && !codes.has(value)) {
      options.push({ value, label: value, description: value, search: value });
    }
  }
  return options;
}
