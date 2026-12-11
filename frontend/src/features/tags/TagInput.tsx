import { Select, Tag, theme } from "antd";

export const TAG_MAX_LENGTH = 50;
export const MAX_TAGS_PER_OPERATION = 20;

/** Нормализует ввод тегов: разбивает по пробелам, приводит к нижнему регистру и убирает дубли. */
export function normalizeTagInput(raw: readonly string[]): string[] {
  const result: string[] = [];
  const seen = new Set<string>();
  for (const item of raw) {
    for (const part of item.split(/\s+/)) {
      const normalized = part.trim().toLowerCase();
      if (!normalized || seen.has(normalized)) continue;
      seen.add(normalized);
      result.push(normalized);
    }
  }
  return result;
}

/** Проверяет ограничения тегов операции: запрет `#`/`,`/пробелов, длина ≤ 50, количество ≤ 20. */
export function validateTags(tags: readonly string[] | undefined): string | null {
  if (!tags || tags.length === 0) return null;
  if (tags.length > MAX_TAGS_PER_OPERATION) {
    return `Не более ${MAX_TAGS_PER_OPERATION} тегов`;
  }
  for (const tag of tags) {
    const trimmed = tag.trim();
    if (!trimmed) return "Тег не может быть пустым";
    if (trimmed.includes("#")) return "Теги указываются без символа «#»";
    if (trimmed.includes(",")) return "Тег не может содержать запятую";
    if (/\s/.test(trimmed)) return "Тег не может содержать пробелы";
    if (trimmed.length > TAG_MAX_LENGTH) return `Длина тега не более ${TAG_MAX_LENGTH} символов`;
  }
  return null;
}

export interface TagInputProps {
  id?: string;
  "aria-label"?: string;
  value?: string[];
  onChange?: (value: string[]) => void;
  suggestions: readonly string[];
  disabled?: boolean;
  placeholder?: string;
}

/** Поле ввода тегов без `#`: разделение по пробелу и Enter, автоподсказки и чипы на токенах темы. */
export function TagInput({
  id,
  "aria-label": ariaLabel,
  value,
  onChange,
  suggestions,
  disabled,
  placeholder = "Введите теги через пробел",
}: TagInputProps) {
  const { token } = theme.useToken();

  return (
    <Select<string[]>
      id={id}
      aria-label={ariaLabel}
      mode="tags"
      value={value ?? []}
      onChange={(next) => onChange?.(normalizeTagInput(next))}
      tokenSeparators={[" "]}
      allowClear
      disabled={disabled}
      placeholder={placeholder}
      notFoundContent={null}
      style={{ width: "100%", maxWidth: "100%", minWidth: 0 }}
      options={suggestions.map((tag) => ({ value: tag, label: tag }))}
      showSearch={{
        optionFilterProp: "label",
        filterOption: (input, option) =>
          String(option?.label ?? "")
            .toLowerCase()
            .includes(input.trim().toLowerCase()),
      }}
      tagRender={({ label, closable, onClose }) => (
        <Tag
          closable={closable && !disabled}
          onClose={onClose}
          onMouseDown={(event) => {
            event.preventDefault();
            event.stopPropagation();
          }}
          style={{
            display: "inline-flex",
            alignItems: "center",
            maxWidth: "100%",
            boxSizing: "border-box",
            marginInlineEnd: 4,
            marginBlock: 2,
            backgroundColor: token.colorFillSecondary,
            borderColor: token.colorBorderSecondary,
            color: token.colorText,
          }}
          styles={{
            close: { flexShrink: 0 },
          }}
        >
          <span
            title={typeof label === "string" ? label : undefined}
            style={{
              minWidth: 0,
              overflow: "hidden",
              textOverflow: "ellipsis",
              whiteSpace: "nowrap",
            }}
          >
            {label}
          </span>
        </Tag>
      )}
    />
  );
}
