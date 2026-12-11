import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import {
  MAX_TAGS_PER_OPERATION,
  normalizeTagInput,
  TAG_MAX_LENGTH,
  TagInput,
  validateTags,
} from "./TagInput";

function ControlledTagInput({
  suggestions = [],
  initial = [],
  onChangeSpy,
}: {
  suggestions?: string[];
  initial?: string[];
  onChangeSpy?: (value: string[]) => void;
}) {
  const [value, setValue] = useState<string[]>(initial);
  return (
    <TagInput
      aria-label="Теги"
      suggestions={suggestions}
      value={value}
      onChange={(next) => {
        setValue(next);
        onChangeSpy?.(next);
      }}
    />
  );
}

describe("validateTags", () => {
  it("принимает пустой список и корректные теги", () => {
    expect(validateTags(undefined)).toBeNull();
    expect(validateTags([])).toBeNull();
    expect(validateTags(["поездка", "кафе", "a".repeat(TAG_MAX_LENGTH)])).toBeNull();
  });

  it("отклоняет `#`, запятую, внутренние пробелы и пустой тег", () => {
    expect(validateTags(["#такси"])).toMatch(/#/);
    expect(validateTags(["a,b"])).toMatch(/запят/i);
    expect(validateTags(["две части"])).toMatch(/пробел/i);
    expect(validateTags([""])).toMatch(/пуст/i);
  });

  it("отклоняет длину > 50 и количество > 20", () => {
    expect(validateTags(["a".repeat(TAG_MAX_LENGTH + 1)])).toMatch(/50/);
    const tooMany = Array.from({ length: MAX_TAGS_PER_OPERATION + 1 }, (_, i) => `t${i}`);
    expect(validateTags(tooMany)).toMatch(/20/);
  });
});

describe("normalizeTagInput", () => {
  it("разбивает по пробелам, приводит к нижнему регистру и убирает дубли", () => {
    expect(normalizeTagInput(["  Поездка ", "такси кафе", "поездка", ""])).toEqual([
      "поездка",
      "такси",
      "кафе",
    ]);
  });
});

describe("TagInput", () => {
  it("разделяет ввод по пробелу и Enter и отображает чипы без `#`", async () => {
    const onChangeSpy = vi.fn();
    render(<ControlledTagInput suggestions={["поездка", "работа"]} onChangeSpy={onChangeSpy} />);

    const input = screen.getByRole("combobox", { name: "Теги" });
    await userEvent.click(input);
    await userEvent.type(input, "Кафе ");
    expect(onChangeSpy).toHaveBeenLastCalledWith(["кафе"]);

    await userEvent.type(input, "Такси");
    fireEvent.keyDown(input, { key: "Enter", code: "Enter", keyCode: 13, which: 13 });
    expect(onChangeSpy).toHaveBeenLastCalledWith(["кафе", "такси"]);

    const chips = document.querySelectorAll(".ant-tag");
    expect(Array.from(chips).map((chip) => chip.textContent)).toEqual(["кафе", "такси"]);
  });

  it("фильтрует автоподсказки по подстроке без учёта регистра и выбирает подсказку", async () => {
    const onChangeSpy = vi.fn();
    render(
      <ControlledTagInput
        suggestions={["зарплата", "командировка", "поездка"]}
        onChangeSpy={onChangeSpy}
      />,
    );

    const input = screen.getByRole("combobox", { name: "Теги" });
    await userEvent.type(input, "ЕЗД");

    const dropdown = document.querySelector(".ant-select-dropdown") as HTMLElement;
    const option = dropdown.querySelector(
      '.ant-select-item-option[title="поездка"]',
    ) as HTMLElement;
    expect(option).toBeInTheDocument();
    expect(within(dropdown).queryByText("зарплата")).not.toBeInTheDocument();

    await userEvent.click(option);
    expect(onChangeSpy).toHaveBeenLastCalledWith(["поездка"]);
  });

  it("удаляет чип по клику на крестик", async () => {
    const onChangeSpy = vi.fn();
    render(<ControlledTagInput initial={["поездка", "кафе"]} onChangeSpy={onChangeSpy} />);

    const closeIcons = document.querySelectorAll(".ant-tag-close-icon");
    expect(closeIcons).toHaveLength(2);
    await userEvent.click(closeIcons[0] as HTMLElement);
    expect(onChangeSpy).toHaveBeenLastCalledWith(["кафе"]);
  });

  it("ограничивает ширину чипа длинного тега (50 символов), обрезает текст с title и сохраняет крестик", async () => {
    const longTag = "т".repeat(TAG_MAX_LENGTH);
    const onChangeSpy = vi.fn();
    render(<ControlledTagInput initial={[longTag]} onChangeSpy={onChangeSpy} />);

    const chip = document.querySelector<HTMLElement>(".ant-tag");
    expect(chip).not.toBeNull();
    expect(chip).toHaveStyle({
      maxWidth: "100%",
      boxSizing: "border-box",
    });

    const labelNode = screen.getByText(longTag);
    expect(labelNode).toHaveAttribute("title", longTag);
    expect(labelNode).toHaveStyle({
      minWidth: "0",
      overflow: "hidden",
      textOverflow: "ellipsis",
      whiteSpace: "nowrap",
    });

    const closeIcon = chip?.querySelector<HTMLElement>(".ant-tag-close-icon");
    expect(closeIcon).not.toBeNull();
    expect(closeIcon).toHaveStyle({ flexShrink: "0" });

    await userEvent.click(closeIcon as HTMLElement);
    expect(onChangeSpy).toHaveBeenLastCalledWith([]);
  });
});
