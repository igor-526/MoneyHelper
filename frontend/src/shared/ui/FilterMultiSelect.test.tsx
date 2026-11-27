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

it("снимает полный выбор", async () => {
  const onChange = vi.fn();
  render(
    <FilterMultiSelect label="Кошельки" value={undefined} options={options} onChange={onChange} />,
  );
  await userEvent.click(screen.getByRole("combobox", { name: "Кошельки" }));
  await userEvent.click(await screen.findByText("Выбрать всё"));
  expect(onChange).toHaveBeenCalledWith([]);
});
