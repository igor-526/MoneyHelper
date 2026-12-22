import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import dayjs from "dayjs";
import { describe, expect, it, vi } from "vitest";
import type { Transaction } from "@/types/api/transactions";
import { TransactionCard } from "./TransactionCard";

const CURRENCY_CODE_BY_ID = new Map([
  ["cur1", "USD"],
  ["cur2", "RUB"],
]);

const TRANSACTION: Transaction = {
  id: "t1",
  wallet_id: "w1",
  category_id: "c1",
  legs: [{ currency_id: "cur1", amount: "150.00" }],
  occurred_at: "2026-03-05T12:30:00Z",
  comment: null,
  tags: [],
  created_at: "2026-03-05T12:30:00Z",
  updated_at: null,
};

const MULTI_LEG_TRANSACTION: Transaction = {
  ...TRANSACTION,
  id: "t2",
  legs: [
    { currency_id: "cur1", amount: "150.00" },
    { currency_id: "cur2", amount: "300.00" },
  ],
};

describe("TransactionCard", () => {
  it("отображает все резолвленные поля карточки (одна нога — регресс)", () => {
    render(
      <TransactionCard
        transaction={TRANSACTION}
        walletName="Наличные"
        category={{ name: "Зарплата", icon: "banknote" }}
        currencyCodeById={CURRENCY_CODE_BY_ID}
        onEdit={vi.fn()}
      />,
    );

    expect(screen.getByText("Зарплата")).toBeInTheDocument();
    expect(screen.queryByText("Доход")).not.toBeInTheDocument();
    expect(screen.getByText("150.00 USD")).toBeInTheDocument();
    // Формат даты зависит от локальной таймзоны окружения теста, поэтому она сравнивается тем же способом.
    expect(
      screen.getByText(`Наличные · ${dayjs(TRANSACTION.occurred_at).format("DD.MM.YYYY HH:mm")}`),
    ).toBeInTheDocument();
  });

  it("отображает комментарий, если он задан", () => {
    render(
      <TransactionCard
        transaction={{ ...TRANSACTION, comment: "Серый рюкзак" }}
        walletName="Наличные"
        category={{ name: "Зарплата", icon: "banknote" }}
        currencyCodeById={CURRENCY_CODE_BY_ID}
        onEdit={vi.fn()}
      />,
    );

    expect(screen.getByText("Серый рюкзак")).toBeInTheDocument();
  });

  it("не рендерит строку комментария, если он не задан", () => {
    const { container } = render(
      <TransactionCard
        transaction={TRANSACTION}
        walletName="Наличные"
        category={{ name: "Зарплата", icon: "banknote" }}
        currencyCodeById={CURRENCY_CODE_BY_ID}
        onEdit={vi.fn()}
      />,
    );

    // Комментарий — единственный необязательный текстовый блок карточки; проверяем количество
    // `Typography.Text[type=secondary]`, а не конкретный текст, которого по определению нет.
    expect(container.querySelectorAll(".ant-typography-secondary")).toHaveLength(1);
  });

  it("отображает список строк с суммами всех валют при нескольких ногах", () => {
    render(
      <TransactionCard
        transaction={MULTI_LEG_TRANSACTION}
        walletName="Наличные"
        category={{ name: "Зарплата", icon: "banknote" }}
        currencyCodeById={CURRENCY_CODE_BY_ID}
        onEdit={vi.fn()}
      />,
    );

    expect(screen.getByText("150.00 USD")).toBeInTheDocument();
    expect(screen.getByText("300.00 RUB")).toBeInTheDocument();
  });

  it("рендерится без падения, пока walletName/category не резолвлены, а код валюты отсутствует в карте", () => {
    render(
      <TransactionCard
        transaction={TRANSACTION}
        walletName={undefined}
        category={undefined}
        currencyCodeById={new Map()}
        onEdit={vi.fn()}
      />,
    );

    expect(screen.getByRole("button")).toBeInTheDocument();
  });

  it("нажатие на карточку вызывает onEdit с операцией (в том числе при нескольких ногах)", async () => {
    const onEdit = vi.fn();
    render(
      <TransactionCard
        transaction={MULTI_LEG_TRANSACTION}
        walletName="Наличные"
        category={{ name: "Зарплата", icon: "banknote" }}
        currencyCodeById={CURRENCY_CODE_BY_ID}
        onEdit={onEdit}
      />,
    );

    await userEvent.click(screen.getByText("Зарплата"));

    expect(onEdit).toHaveBeenCalledWith(MULTI_LEG_TRANSACTION);
  });

  it("Enter и пробел на карточке вызывают onEdit", async () => {
    const onEdit = vi.fn();
    render(
      <TransactionCard
        transaction={TRANSACTION}
        walletName="Наличные"
        category={{ name: "Зарплата", icon: "banknote" }}
        currencyCodeById={CURRENCY_CODE_BY_ID}
        onEdit={onEdit}
      />,
    );

    screen.getByRole("button").focus();
    await userEvent.keyboard("{Enter}");
    await userEvent.keyboard(" ");

    expect(onEdit).toHaveBeenCalledTimes(2);
  });

  it("не содержит кнопок «Редактировать» и «Удалить»", () => {
    render(
      <TransactionCard
        transaction={TRANSACTION}
        walletName="Наличные"
        category={{ name: "Зарплата", icon: "banknote" }}
        currencyCodeById={CURRENCY_CODE_BY_ID}
        onEdit={vi.fn()}
      />,
    );

    expect(screen.queryByRole("button", { name: "Редактировать" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Удалить" })).not.toBeInTheDocument();
  });
});

it.each([
  ["360.00", "360.00 RUB"],
  [null, "Нет курса к RUB"],
])("показывает эквивалент %s для валютного расхода", (workspace_amount, label) => {
  render(
    <TransactionCard
      transaction={{ ...TRANSACTION, workspace_amount }}
      walletName="Карта"
      category={undefined}
      currencyCodeById={CURRENCY_CODE_BY_ID}
      workspaceCurrencyId="cur2"
      onEdit={vi.fn()}
    />,
  );
  expect(screen.getByText("150.00 USD")).toBeInTheDocument();
  expect(screen.getByText(label)).toBeInTheDocument();
});

it("показывает целое число для валюты без дробной части и без дублирования", () => {
  render(
    <TransactionCard
      transaction={{ ...TRANSACTION, workspace_amount: "150.00000000" }}
      walletName="Карта"
      category={undefined}
      currencyCodeById={new Map([["cur1", "VND"]])}
      decimalPlacesById={new Map([["cur1", 0]])}
      workspaceCurrencyId="cur1"
      onEdit={vi.fn()}
    />,
  );
  expect(screen.getAllByText("150 VND")).toHaveLength(1);
});

describe("TransactionCard: вложения", () => {
  const FILES = [
    {
      id: "f1",
      filename: "receipt.jpg",
      content_type: "image/jpeg",
      size_bytes: 1024,
      url: "https://cdn.test/receipt.jpg",
      is_image: true,
    },
    {
      id: "f2",
      filename: "check.pdf",
      content_type: "application/pdf",
      size_bytes: 4096,
      url: "https://cdn.test/check.pdf",
      is_image: false,
    },
  ];

  it("показывает индикатор вложений и открывает просмотрщик без вызова onEdit", async () => {
    const onEdit = vi.fn();
    render(
      <TransactionCard
        transaction={{ ...TRANSACTION, files: FILES }}
        walletName="Наличные"
        category={{ name: "Зарплата", icon: "banknote" }}
        currencyCodeById={CURRENCY_CODE_BY_ID}
        onEdit={onEdit}
      />,
    );

    const indicator = screen.getByRole("button", { name: "Вложений: 2" });
    expect(indicator).toHaveTextContent("2");

    await userEvent.click(indicator);

    expect(onEdit).not.toHaveBeenCalled();
    expect(await screen.findByText("Вложения")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "receipt.jpg" })).toHaveAttribute("src", FILES[0]?.url);
    expect(screen.getByRole("link", { name: "Открыть файл check.pdf" })).toHaveAttribute(
      "target",
      "_blank",
    );
  });

  it("в режиме выбора клик по карточке с вложениями вызывает onSelect и не открывает просмотрщик", async () => {
    const onSelect = vi.fn();
    const onEdit = vi.fn();
    render(
      <TransactionCard
        transaction={{ ...TRANSACTION, files: FILES }}
        walletName="Наличные"
        category={{ name: "Зарплата", icon: "banknote" }}
        currencyCodeById={CURRENCY_CODE_BY_ID}
        selectionMode
        selected={false}
        onSelect={onSelect}
        onEdit={onEdit}
      />,
    );

    expect(screen.getByLabelText("Вложений: 2")).toBeInTheDocument();
    await userEvent.click(screen.getByLabelText("Вложений: 2"));

    expect(onSelect).toHaveBeenCalledTimes(1);
    expect(onEdit).not.toHaveBeenCalled();
    expect(screen.queryByText("Вложения")).not.toBeInTheDocument();
  });

  it("не показывает индикатор вложений, если файлов нет", () => {
    render(
      <TransactionCard
        transaction={{ ...TRANSACTION, files: [] }}
        walletName="Наличные"
        category={{ name: "Зарплата", icon: "banknote" }}
        currencyCodeById={CURRENCY_CODE_BY_ID}
        onEdit={vi.fn()}
      />,
    );

    expect(screen.queryByLabelText(/Вложений:/)).not.toBeInTheDocument();
  });

  it("отображает чипы тегов без «#» и не рендерит блок при пустом списке тегов", () => {
    const { rerender } = render(
      <TransactionCard
        transaction={{ ...TRANSACTION, tags: ["поездка", "кафе"] }}
        walletName="Наличные"
        category={{ name: "Зарплата", icon: "banknote" }}
        currencyCodeById={CURRENCY_CODE_BY_ID}
        onEdit={vi.fn()}
      />,
    );

    const tagsGroup = screen.getByLabelText("Теги");
    expect(tagsGroup).toHaveTextContent("поездка");
    expect(tagsGroup).toHaveTextContent("кафе");
    expect(tagsGroup).not.toHaveTextContent("#");

    rerender(
      <TransactionCard
        transaction={{ ...TRANSACTION, tags: [] }}
        walletName="Наличные"
        category={{ name: "Зарплата", icon: "banknote" }}
        currencyCodeById={CURRENCY_CODE_BY_ID}
        onEdit={vi.fn()}
      />,
    );

    expect(screen.queryByLabelText("Теги")).not.toBeInTheDocument();
  });

  it("клик по чипу тега не мешает редактированию и выделению карточки", async () => {
    const onEdit = vi.fn();
    const onSelect = vi.fn();
    const { rerender } = render(
      <TransactionCard
        transaction={{ ...TRANSACTION, tags: ["поездка"] }}
        walletName="Наличные"
        category={{ name: "Зарплата", icon: "banknote" }}
        currencyCodeById={CURRENCY_CODE_BY_ID}
        onEdit={onEdit}
      />,
    );

    await userEvent.click(screen.getByText("поездка"));
    expect(onEdit).toHaveBeenCalledTimes(1);

    rerender(
      <TransactionCard
        transaction={{ ...TRANSACTION, tags: ["поездка"] }}
        walletName="Наличные"
        category={{ name: "Зарплата", icon: "banknote" }}
        currencyCodeById={CURRENCY_CODE_BY_ID}
        selectionMode
        selected={false}
        onSelect={onSelect}
        onEdit={onEdit}
      />,
    );

    await userEvent.click(screen.getByText("поездка"));
    expect(onSelect).toHaveBeenCalledTimes(1);
    expect(onEdit).toHaveBeenCalledTimes(1);
  });

  it("ограничивает ширину и переносит длинный тег (50 символов) внутри карточки", () => {
    const longTag = "а".repeat(50);
    render(
      <TransactionCard
        transaction={{ ...TRANSACTION, tags: [longTag] }}
        walletName="Наличные"
        category={{ name: "Зарплата", icon: "banknote" }}
        currencyCodeById={CURRENCY_CODE_BY_ID}
        onEdit={vi.fn()}
      />,
    );

    const tagsGroup = screen.getByLabelText("Теги");
    expect(tagsGroup).toHaveStyle({ minWidth: "0" });

    const chip = tagsGroup.querySelector<HTMLElement>(".ant-tag");
    expect(chip).not.toBeNull();
    expect(chip).toHaveTextContent(longTag);
    expect(chip).toHaveStyle({
      maxWidth: "100%",
      whiteSpace: "normal",
      overflowWrap: "anywhere",
    });
  });
});
