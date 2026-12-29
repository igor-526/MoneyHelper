import { Button, Collapse, Flex, Input, Select, Typography, theme } from "antd";
import { useId, useState } from "react";
import { useExpensePositionUnits } from "@/features/transactions/hooks/useExpensePositionUnits";
import { useIsMobile } from "@/hooks/useIsMobile";
import { formatAmount } from "@/lib/moneyInput";
import {
  emptyPosition,
  MAX_EXPENSE_POSITIONS,
  type PositionDraft,
  type PositionErrors,
} from "@/lib/transactions/expensePositions";
import { positionUnitOptions } from "@/lib/transactions/expenseUnits";
import type { Currency } from "@/types/api/currencies";
import { Icon, MoneyInput } from "@/ui";

const desktopColumns = "minmax(0, 2fr) minmax(0, 1fr) minmax(0, 1fr) minmax(0, 1.2fr) 44px";
const mobileColumns = "minmax(0, 1fr) minmax(0, 1fr) 44px";

interface Props {
  value?: PositionDraft[];
  onChange: (positions: PositionDraft[]) => void;
  currency?: Currency;
  disabled?: boolean;
  errors?: PositionErrors;
}

function FieldErrors({ errors }: { errors?: string[] }) {
  return errors?.map((error, index) => (
    <Typography.Text type="danger" key={index}>
      {error}
    </Typography.Text>
  ));
}

export function ExpensePositionsEditor({
  value = [],
  onChange,
  currency,
  disabled,
  errors,
}: Props) {
  const [open, setOpen] = useState(Boolean(errors));
  const units = useExpensePositionUnits(open && value.length > 0);
  const unitOptions = positionUnitOptions(units.data ?? [], []);
  const knownUnits = new Set(unitOptions.map(({ value }) => value));
  const [lastErrors, setLastErrors] = useState(errors);
  const prefix = useId();
  const mobile = useIsMobile();
  const { token } = theme.useToken();
  if (lastErrors !== errors) {
    setLastErrors(errors);
    if (errors) setOpen(true);
  }

  function edit(key: string, changes: Partial<PositionDraft>) {
    onChange(value.map((row) => (key === row.key ? { ...row, ...changes } : row)));
  }

  const amountLabel = currency ? `Сумма позиции (${currency.code})` : "Сумма позиции";

  return (
    <Collapse
      activeKey={open ? ["positions"] : []}
      onChange={(keys) => setOpen(keys.includes("positions"))}
      destroyOnHidden
      items={[
        {
          key: "positions",
          label: value.length ? `Позиции (${value.length})` : "Позиции",
          children: open && (
            <Flex vertical gap={12}>
              <FieldErrors errors={errors?.list} />
              {!mobile && value.length > 0 && (
                <div
                  aria-hidden="true"
                  style={{ display: "grid", gridTemplateColumns: desktopColumns, gap: 8 }}
                >
                  <Typography.Text strong>Наименование</Typography.Text>
                  <Typography.Text strong>Количество</Typography.Text>
                  <Typography.Text strong>Ед. изм.</Typography.Text>
                  <Typography.Text strong>Сумма</Typography.Text>
                </div>
              )}
              {value.map((row, index) => {
                const id = `${prefix}-${row.key}`;
                const rowErrors = errors?.rows[row.key];
                return (
                  <div
                    role="group"
                    aria-label={`Позиция ${index + 1}`}
                    key={row.key}
                    style={{
                      display: "grid",
                      gridTemplateColumns: mobile ? mobileColumns : desktopColumns,
                      alignItems: "start",
                      overflowWrap: "anywhere",
                      gap: 8,
                      padding: mobile ? 8 : 0,
                      border: mobile ? `1px solid ${token.colorBorderSecondary}` : undefined,
                      borderRadius: token.borderRadius,
                    }}
                  >
                    <Flex vertical gap={4} style={mobile ? { gridColumn: "1 / -1" } : undefined}>
                      {mobile && <label htmlFor={`${id}-name`}>Наименование</label>}
                      <Input
                        id={`${id}-name`}
                        aria-label="Наименование"
                        value={row.name}
                        status={rowErrors?.name ? "error" : undefined}
                        aria-invalid={Boolean(rowErrors?.name)}
                        disabled={disabled}
                        onChange={(event) => edit(row.key, { name: event.target.value })}
                      />
                      <FieldErrors errors={rowErrors?.name} />
                    </Flex>
                    <Flex vertical gap={4}>
                      {mobile && <label htmlFor={`${id}-quantity`}>Количество</label>}
                      <MoneyInput
                        id={`${id}-quantity`}
                        aria-label="Количество"
                        value={row.quantity}
                        status={rowErrors?.quantity ? "error" : undefined}
                        disabled={disabled}
                        onChange={(quantity) => edit(row.key, { quantity })}
                      />
                      <FieldErrors errors={rowErrors?.quantity} />
                      {row.quantityHint && (
                        <Typography.Text type="secondary">
                          В чеке «{row.quantityHint}»
                        </Typography.Text>
                      )}
                    </Flex>
                    <Flex vertical gap={4} style={mobile ? { gridColumn: "2 / -1" } : undefined}>
                      {mobile && <label htmlFor={`${id}-unit`}>Ед. изм.</label>}
                      <Select
                        id={`${id}-unit`}
                        aria-label="Единица измерения"
                        placeholder="—"
                        value={row.unit || undefined}
                        options={
                          row.unit && !knownUnits.has(row.unit)
                            ? [...positionUnitOptions([], [row.unit]), ...unitOptions]
                            : unitOptions
                        }
                        loading={units.isFetching}
                        optionRender={({ data }) => data.description}
                        showSearch={{ optionFilterProp: "search" }}
                        popupMatchSelectWidth={240}
                        allowClear
                        status={rowErrors?.unit ? "error" : undefined}
                        aria-invalid={Boolean(rowErrors?.unit)}
                        disabled={disabled}
                        onChange={(unit: string | undefined) => edit(row.key, { unit: unit ?? "" })}
                      />
                      <FieldErrors errors={rowErrors?.unit} />
                    </Flex>
                    <Flex vertical gap={4} style={mobile ? { gridColumn: "1 / 3" } : undefined}>
                      {mobile && <label htmlFor={`${id}-amount`}>Сумма</label>}
                      <MoneyInput
                        id={`${id}-amount`}
                        aria-label={amountLabel}
                        value={row.amount}
                        suffix={currency?.code}
                        status={rowErrors?.amount ? "error" : undefined}
                        disabled={disabled}
                        onChange={(amount) => edit(row.key, { amount })}
                      />
                      <FieldErrors errors={rowErrors?.amount} />
                      {row.amountHint && (
                        <Typography.Text type="secondary">
                          Исходная сумма {formatAmount(row.amountHint.amount, 0)}{" "}
                          {row.amountHint.currency}
                        </Typography.Text>
                      )}
                    </Flex>
                    <Button
                      aria-label={`Удалить позицию ${index + 1}`}
                      title="Удалить позицию"
                      icon={<Icon name="trash-2" />}
                      disabled={disabled}
                      style={mobile ? { gridColumn: "3", alignSelf: "end" } : undefined}
                      onClick={() => onChange(value.filter(({ key }) => row.key !== key))}
                    />
                    {rowErrors?.row && (
                      <Flex vertical style={{ gridColumn: "1 / -1" }}>
                        <FieldErrors errors={rowErrors.row} />
                      </Flex>
                    )}
                  </div>
                );
              })}
              <Button
                htmlType="button"
                icon={<Icon name="plus" />}
                disabled={disabled || value.length >= MAX_EXPENSE_POSITIONS}
                onClick={() => onChange([...value, emptyPosition(crypto.randomUUID())])}
              >
                Добавить позицию
              </Button>
            </Flex>
          ),
        },
      ]}
    />
  );
}
