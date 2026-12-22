import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { FilterMultiSelect } from "./FilterMultiSelect";

const options = [
  { value: "a", label: "Первый" },
  { value: "b", label: "Второй" },
];

it("показывает команды первыми и обновляет только значения фильтра", async () => {
  const onChange = vi.fn();
  render(
    <FilterMultiSelect label="Кошельки" value={["a"]} options={options} onChange={onChange} />,
  );

  await userEvent.click(screen.getByRole("combobox", { name: "Кошельки" }));
  const chooseAll = await screen.findByText("Выбрать всё");
  const invert = screen.getByText("Инвертировать выбор");
  expect(chooseAll.compareDocumentPosition(invert)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
  expect(invert.compareDocumentPosition(screen.getByText("Второй"))).toBe(
    Node.DOCUMENT_POSITION_FOLLOWING,
  );
  await userEvent.click(invert);
  expect(onChange).toHaveBeenLastCalledWith(["b"]);
  await userEvent.click(chooseAll);
  expect(onChange).toHaveBeenLastCalledWith(["a", "b"]);
});

it.each(["Выбрать всё", "Инвертировать выбор"])("%s снимает полный выбор", async (command) => {
  const onChange = vi.fn();
  render(
    <FilterMultiSelect label="Кошельки" value={["a", "b"]} options={options} onChange={onChange} />,
  );
  await userEvent.click(screen.getByRole("combobox", { name: "Кошельки" }));
  await userEvent.click(await screen.findByText(command));
  expect(onChange).toHaveBeenCalledWith([]);
});

it("оставляет undefined пустым после загрузки опций и выбирает только первый пункт", async () => {
  const onChange = vi.fn();
  const { container, rerender } = render(
    <FilterMultiSelect label="Кошельки" value={undefined} options={[]} onChange={onChange} />,
  );
  expect(container.querySelectorAll(".ant-select-selection-item")).toHaveLength(0);
  rerender(
    <FilterMultiSelect label="Кошельки" value={undefined} options={options} onChange={onChange} />,
  );
  expect(container.querySelectorAll(".ant-select-selection-item")).toHaveLength(0);
  expect(onChange).not.toHaveBeenCalled();
  await userEvent.click(screen.getByRole("combobox", { name: "Кошельки" }));
  await userEvent.click(await screen.findByText("Первый"));
  expect(onChange).toHaveBeenCalledExactlyOnceWith(["a"]);
});

it.each(["Выбрать всё", "Инвертировать выбор"])(
  "%s выбирает все пункты из пустого состояния",
  async (command) => {
    const onChange = vi.fn();
    render(
      <FilterMultiSelect
        label="Кошельки"
        value={undefined}
        options={options}
        onChange={onChange}
      />,
    );
    await userEvent.click(screen.getByRole("combobox", { name: "Кошельки" }));
    await userEvent.click(await screen.findByText(command));
    expect(onChange).toHaveBeenCalledExactlyOnceWith(["a", "b"]);
  },
);

it("сохраняет явный выбор при добавлении опций и снимает последний пункт", async () => {
  const onChange = vi.fn();
  const { container, rerender } = render(
    <FilterMultiSelect label="Кошельки" value={["a"]} options={[]} onChange={onChange} />,
  );
  rerender(
    <FilterMultiSelect label="Кошельки" value={["a"]} options={options} onChange={onChange} />,
  );
  expect(container.querySelectorAll(".ant-select-selection-item")).toHaveLength(1);
  await userEvent.click(screen.getByRole("combobox", { name: "Кошельки" }));
  await userEvent.click(await screen.findByText("Первый"));
  expect(onChange).toHaveBeenCalledExactlyOnceWith([]);
});

it("отключает команды без опций и не меняет явный пустой выбор", async () => {
  const onChange = vi.fn();
  render(<FilterMultiSelect label="Кошельки" value={[]} options={[]} onChange={onChange} />);
  await userEvent.click(screen.getByRole("combobox", { name: "Кошельки" }));
  for (const command of ["Выбрать всё", "Инвертировать выбор"]) {
    const option = await screen.findByText(command);
    expect(option.closest(".ant-select-item-option")).toHaveClass(
      "ant-select-item-option-disabled",
    );
    await userEvent.click(option);
  }
  expect(onChange).not.toHaveBeenCalled();
});

it.each([undefined, []])("отключает внешнюю кнопку очистки при пустом выборе %j", async (value) => {
  const onChange = vi.fn();
  render(
    <FilterMultiSelect label="Кошельки" value={value} options={options} onChange={onChange} />,
  );
  const clear = screen.getByRole("button", { name: "Очистить фильтр: Кошельки" });
  const select = screen.getByRole("combobox", { name: "Кошельки" }).closest(".ant-select");
  expect(clear).toBeDisabled();
  expect(clear).toHaveAttribute("title", "Очистить фильтр: Кошельки");
  expect(select).not.toContainElement(clear);
  expect(select?.nextElementSibling).toBe(clear);
  expect(select).toHaveStyle({ flex: "1", minWidth: "0" });
  expect(clear).toHaveStyle({ minWidth: "44px", minHeight: "44px", flexShrink: "0" });
  expect(clear.parentElement).toHaveStyle({ gap: "8px" });
  await userEvent.click(clear);
  expect(onChange).not.toHaveBeenCalled();
  expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
});

it.each([
  { value: ["a", "b"], available: options },
  { value: ["unknown"], available: [] },
])(
  "очищает весь выбор внешней кнопкой без открытия списка: $value",
  async ({ value, available }) => {
    const onChange = vi.fn();
    render(
      <FilterMultiSelect label="Кошельки" value={value} options={available} onChange={onChange} />,
    );
    const clear = screen.getByRole("button", { name: "Очистить фильтр: Кошельки" });
    expect(clear).toBeEnabled();
    expect(clear.querySelector('[data-icon="x"]')).toBeInTheDocument();
    await userEvent.click(clear);
    expect(onChange).toHaveBeenCalledExactlyOnceWith([]);
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  },
);

it.each(["{Enter}", " "])("кнопка очистки доступна с клавиатуры: %s", async (key) => {
  const onChange = vi.fn();
  render(
    <FilterMultiSelect label="Кошельки" value={["a"]} options={options} onChange={onChange} />,
  );
  await userEvent.tab();
  expect(screen.getByRole("combobox", { name: "Кошельки" })).toHaveFocus();
  await userEvent.tab();
  expect(screen.getByRole("button", { name: "Очистить фильтр: Кошельки" })).toHaveFocus();
  await userEvent.keyboard(key);
  expect(onChange).toHaveBeenCalledExactlyOnceWith([]);
  expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
});
