import { Button, Flex, Select, Typography } from "antd";
import { Icon } from "./Icon";

interface Props {
  label: string;
  options: { value: string; label: string }[];
  value: string[] | undefined;
  onChange: (value: string[]) => void;
}

const SELECT_ALL = "#select-all";
const INVERT = "#invert";

export function FilterMultiSelect({ label, options, value, onChange }: Props) {
  const available = options.map((option) => option.value);
  const selected = value ?? [];
  const selectedSet = new Set(selected);
  const allSelected = available.every((id) => selectedSet.has(id));

  const handleChange = (next: string[]) => {
    if (next.includes(SELECT_ALL)) {
      onChange(allSelected ? [] : available);
    } else if (next.includes(INVERT)) {
      onChange(available.filter((id) => !selectedSet.has(id)));
    } else {
      onChange(next);
    }
  };

  return (
    <Flex vertical gap={8}>
      <Typography.Text>{label}</Typography.Text>
      <Flex gap={8} align="center">
        <Select
          mode="multiple"
          aria-label={label}
          placeholder={label}
          value={selected}
          options={[
            {
              value: SELECT_ALL,
              label: "Выбрать всё",
              title: allSelected ? "Снять выбор со всех" : undefined,
              disabled: available.length === 0,
            },
            { value: INVERT, label: "Инвертировать выбор", disabled: available.length === 0 },
            ...options,
          ]}
          onChange={handleChange}
          maxTagCount="responsive"
          style={{ flex: 1, minWidth: 0 }}
        />
        <Button
          icon={<Icon name="x" />}
          aria-label={`Очистить фильтр: ${label}`}
          title={`Очистить фильтр: ${label}`}
          disabled={selected.length === 0}
          onClick={() => onChange([])}
          style={{ minWidth: 44, minHeight: 44, flexShrink: 0 }}
        />
      </Flex>
    </Flex>
  );
}
