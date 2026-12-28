import dayjs from "dayjs";
import { formatAmount } from "@/lib/moneyInput";
import type { Product, ProductGroup } from "@/types/api/products";

function scaled(value: string) {
  const negative = value.startsWith("-");
  const unsigned = negative ? value.slice(1) : value;
  const [whole, fraction = ""] = unsigned.split(".");
  return {
    digits: BigInt(`${whole}${fraction}` || "0"),
    scale: fraction.length,
    sign: negative ? -1n : 1n,
  };
}

/** Частное двух денежных строк с 8 знаками после запятой (округление половины вверх). */
export function divideMoney(amount: string, quantity: string): string {
  const left = scaled(amount);
  const right = scaled(quantity);
  if (right.digits === 0n) return amount;
  const scale = 8;
  const numerator = left.sign * right.sign * left.digits * 10n ** BigInt(scale + right.scale);
  const denominator = right.digits * 10n ** BigInt(left.scale);
  let quotient = numerator / denominator;
  const remainder = numerator % denominator;
  if (remainder * 2n >= denominator) quotient += 1n;
  const negative = quotient < 0n;
  const text = (negative ? -quotient : quotient).toString().padStart(scale + 1, "0");
  const cut = text.length - scale;
  return `${negative ? "-" : ""}${text.slice(0, cut)}.${text.slice(cut)}`;
}

export function plural(count: number, forms: [string, string, string]): string {
  const mod10 = count % 10;
  const mod100 = count % 100;
  const form =
    mod10 === 1 && mod100 !== 11
      ? forms[0]
      : mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)
        ? forms[1]
        : forms[2];
  return `${count} ${form}`;
}

export function purchaseLabel(count: number): string {
  return plural(count, ["покупка", "покупки", "покупок"]);
}

export function groupSummary(group: Pick<ProductGroup, "group_count" | "product_count">): string {
  return `${plural(group.group_count, ["подгруппа", "подгруппы", "подгрупп"])}, ${plural(group.product_count, ["товар", "товара", "товаров"])}`;
}

/** Цена за единицу последней покупки. Для товара без покупок — null. */
export function formatUnitPrice(product: Product): string | null {
  if (
    product.purchase_count === 0 ||
    product.last_amount === null ||
    product.last_quantity === null ||
    product.last_currency_code === null
  ) {
    return null;
  }
  const money = `${formatAmount(divideMoney(product.last_amount, product.last_quantity))} ${product.last_currency_code}`;
  const withUnit = product.last_unit ? `${money} за ${product.last_unit}` : money;
  if (!product.last_purchase_date) return withUnit;
  return `${withUnit}, ${dayjs(product.last_purchase_date).format("DD.MM.YYYY")}`;
}
