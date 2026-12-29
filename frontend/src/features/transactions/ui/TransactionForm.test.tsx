import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { WorkspaceContext } from "@/features/workspaces/hooks/WorkspaceContext";
import { ApiError, ApiClientProvider } from "@/api";
import { createQueryClient } from "@/app/createQueryClient";
import { ToastProvider } from "@/app/ToastProvider";
import { DESKTOP_QUERY } from "@/hooks/useIsMobile";
import { type FakeHandler, FakeApiClient } from "@/test/FakeApiClient";
import { createToastSpy } from "@/test/toastSpy";
import { setMedia } from "@/test/matchMedia";
import type { Transaction } from "@/types/api/transactions";
import { TransactionForm } from "./TransactionForm";

const TEST_WORKSPACE_ID = "workspace-1";

const WALLETS = [
  {
    id: "w1",
    name: "Наличные",
    workspace_count: 1,
    auto_topup_category_id: null,
    icon: "wallet",
    currency_id: "cur1",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: null,
  },
  {
    id: "w2",
    name: "Карта",
    workspace_count: 1,
    auto_topup_category_id: null,
    icon: "credit-card",
    currency_id: "cur2",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: null,
  },
];

const CURRENCIES = [
  { id: "cur1", code: "USD", name: "Доллар США", decimal_places: 2 },
  { id: "cur2", code: "RUB", name: "Российский рубль", decimal_places: 2 },
];

const CATEGORIES = [
  {
    id: "c1",
    type: "income",
    name: "Зарплата",
    parent_id: null,
    icon: "banknote",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: null,
  },
  {
    id: "c2",
    type: "expense",
    name: "Продукты",
    parent_id: null,
    icon: "coins",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: null,
  },
];

const TRANSACTION: Transaction = {
  id: "t1",
  wallet_id: "w2",
  category_id: "c2",
  legs: [{ currency_id: "cur2", amount: "25.00" }],
  files: [],
  positions: [],
  workspace_amount: null,
  exclude_from_analytics: false,
  auto_topup_amount: null,
  occurred_at: "2026-02-01T10:00:00Z",
  comment: null,
  tags: [],
  created_at: "2026-02-01T10:00:00Z",
  updated_at: null,
};

function page(items: unknown[]) {
  return { items, total: items.length, limit: 100, offset: 0 };
}

function withFixtures(
  handler: FakeHandler,
  autoTopup = false,
  tagSuggestions: string[] = ["поездка", "обмен"],
): FakeHandler {
  return (request) => {
    if (request.path === "/api/workspaces")
      return page([
        {
          id: TEST_WORKSPACE_ID,
          currency_id: "cur1",
          name: "Основной",
          created_at: "2026-01-01T00:00:00Z",
          updated_at: null,
        },
      ]);
    if (request.path === `/api/workspaces/${TEST_WORKSPACE_ID}/wallets`)
      return page(
        autoTopup ? [WALLETS[0], { ...WALLETS[1], auto_topup_category_id: "c1" }] : WALLETS,
      );
    if (request.path === "/api/currencies") return page(CURRENCIES);
    if (request.path === `/api/workspaces/${TEST_WORKSPACE_ID}/categories`) {
      const type = request.query?.type as string | undefined;
      const items = type ? CATEGORIES.filter((c) => c.type === type) : CATEGORIES;
      return page(items);
    }
    if (request.path === `/api/workspaces/${TEST_WORKSPACE_ID}/tags`) {
      return { items: tagSuggestions };
    }
    return handler(request);
  };
}

/** Настоящий `ToastProvider`, чтобы проверять видимые уведомления, как использует их компонент. */
function setup(handler: FakeHandler, autoTopup = false, tagSuggestions?: string[]) {
  const api = new FakeApiClient(withFixtures(handler, autoTopup, tagSuggestions));
  const client = createQueryClient(createToastSpy());
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>
      <ApiClientProvider client={api}>
        <WorkspaceContext.Provider value={TEST_WORKSPACE_ID}>
          <ToastProvider>{children}</ToastProvider>
        </WorkspaceContext.Provider>
      </ApiClientProvider>
    </QueryClientProvider>
  );
  return { api, wrapper };
}

/**
 * `CurrencyPicker` не пробрасывает `id` во внутренний `Select`, поэтому `getByLabelText` его не находит;
 * находим combobox через `Form.Item`, содержащий подпись поля — работает одинаково для обычных `Select` и
 * `CurrencyPicker`.
 */
function formControl(labelText: string): HTMLElement {
  const label = screen.getByText(labelText);
  const formItem = label.closest(".ant-form-item") as HTMLElement;
  return within(formItem).getByRole("combobox");
}

async function selectOption(labelText: string, optionLabel: string) {
  await userEvent.click(formControl(labelText));
  await userEvent.click(await screen.findByText(optionLabel));
}

/** Текст выбранного значения `Select` по подписи поля, `null` — если ничего не выбрано. */
function selectedLabel(labelText: string): string | null {
  const content = formControl(labelText).closest(".ant-select-content");
  return content?.getAttribute("title") ?? null;
}

async function fillMinimalForm() {
  await selectOption("Кошелёк", "Наличные");
  await selectOption("Категория", "Продукты");
  await userEvent.type(screen.getByLabelText("Сумма (USD)"), "10");
}

describe("TransactionForm", () => {
  it("сохраняет и позволяет снять флаг исключения из аналитики", async () => {
    const { api, wrapper } = setup(() => ({ ...TRANSACTION, exclude_from_analytics: false }));
    render(
      <TransactionForm
        open
        onClose={vi.fn()}
        transaction={{ ...TRANSACTION, exclude_from_analytics: true }}
      />,
      { wrapper },
    );
    const checkbox = await screen.findByRole("checkbox", { name: "Не участвует в аналитике" });
    expect(checkbox).toBeChecked();
    await userEvent.click(checkbox);
    await userEvent.click(screen.getByRole("button", { name: "Сохранить" }));
    await waitFor(() =>
      expect(api.requests.find((request) => request.method === "PUT")?.body).toMatchObject({
        exclude_from_analytics: false,
      }),
    );
  });

  it("создание: тело запроса без валюты и типа", async () => {
    const CREATED = {
      ...TRANSACTION,
      id: "9",
      wallet_id: "w1",
      category_id: "c2",
      legs: [{ currency_id: "cur1", amount: "10" }],
      occurred_at: "2026-01-01T00:00:00Z",
      comment: null,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: null,
    };
    const { api, wrapper } = setup(() => CREATED);
    const onClose = vi.fn();
    render(<TransactionForm open onClose={onClose} />, { wrapper });

    await fillMinimalForm();
    await userEvent.click(screen.getByRole("button", { name: "Создать" }));

    await waitFor(() => expect(onClose).toHaveBeenCalled());
    const request = api.requests.find(
      (r) => r.method === "POST" && r.path === `/api/workspaces/${TEST_WORKSPACE_ID}/transactions`,
    );
    expect(request).toMatchObject({
      body: { wallet_id: "w1", category_id: "c2", amount: "10" },
    });
    expect(request?.body).not.toHaveProperty("currency_id");
    expect(request?.body).not.toHaveProperty("type");
    expect(await screen.findByText("Расход создан")).toBeInTheDocument();
  });

  it("«Добавить ещё»: после создания форма остаётся открытой, сумма очищена, кошелёк и категория сохранены", async () => {
    const { wrapper } = setup(() => TRANSACTION);
    const onClose = vi.fn();
    render(<TransactionForm open onClose={onClose} />, { wrapper });

    await fillMinimalForm();
    await userEvent.click(screen.getByRole("checkbox", { name: "Добавить ещё" }));
    await userEvent.click(screen.getByRole("button", { name: "Создать" }));

    expect(await screen.findByText("Расход создан")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByLabelText("Сумма (USD)")).toHaveValue(""));
    expect(onClose).not.toHaveBeenCalled();
    expect(selectedLabel("Кошелёк")).toBe("Наличные");
    expect(selectedLabel("Категория")).toBe("Продукты");
    expect(screen.getByRole("checkbox", { name: "Добавить ещё" })).toBeChecked();
  });

  it("«Добавить ещё»: флажок в форме редактирования отсутствует", () => {
    const { wrapper } = setup(() => TRANSACTION);
    render(<TransactionForm open transaction={TRANSACTION} onClose={vi.fn()} />, { wrapper });

    expect(screen.queryByRole("checkbox", { name: "Добавить ещё" })).not.toBeInTheDocument();
  });

  it("создание с комментарием: тело запроса содержит comment", async () => {
    const { api, wrapper } = setup(() => TRANSACTION);
    const onClose = vi.fn();
    render(<TransactionForm open onClose={onClose} />, { wrapper });

    await fillMinimalForm();
    await userEvent.type(screen.getByLabelText("Комментарий"), "Серый рюкзак");
    await userEvent.click(screen.getByRole("button", { name: "Создать" }));

    await waitFor(() => expect(onClose).toHaveBeenCalled());
    const request = api.requests.find((r) => r.method === "POST");
    expect(request?.body).toMatchObject({ comment: "Серый рюкзак" });
  });

  it("валюта не выбирается: подпись суммы показывает код валюты кошелька", async () => {
    const { wrapper } = setup(() => TRANSACTION);
    render(<TransactionForm open onClose={vi.fn()} />, { wrapper });

    expect(screen.queryByText("Валюта")).not.toBeInTheDocument();
    expect(screen.getByText("Сумма")).toBeInTheDocument();

    await selectOption("Кошелёк", "Карта");
    expect(await screen.findByLabelText("Сумма (RUB)")).toBeInTheDocument();

    await selectOption("Кошелёк", "Наличные");
    expect(await screen.findByLabelText("Сумма (USD)")).toBeInTheDocument();
  });

  it("категория предлагает только расходные", async () => {
    const { api, wrapper } = setup(() => TRANSACTION);
    render(<TransactionForm open onClose={vi.fn()} />, { wrapper });

    await userEvent.click(formControl("Категория"));

    expect(await screen.findByText("Продукты")).toBeInTheDocument();
    expect(screen.queryByText("Зарплата")).not.toBeInTheDocument();
    expect(screen.queryByText("Тип")).not.toBeInTheDocument();
    expect(
      api.requests.some(
        (r) =>
          r.path === `/api/workspaces/${TEST_WORKSPACE_ID}/categories` &&
          r.query?.type === "expense",
      ),
    ).toBe(true);
  });

  it("редактирование: поля предзаполнены по данным расхода", async () => {
    const { wrapper } = setup(() => TRANSACTION);
    render(<TransactionForm open transaction={TRANSACTION} onClose={vi.fn()} />, { wrapper });

    await waitFor(() => expect(selectedLabel("Кошелёк")).toBe("Карта"));
    expect(await screen.findByText("Продукты")).toBeInTheDocument();
    expect(screen.getByLabelText("Сумма (RUB)")).toHaveValue("25.00");
  });

  it("редактирование: комментарий предзаполнен, пустой комментарий при сохранении очищает его", async () => {
    const WITH_COMMENT = { ...TRANSACTION, comment: "Исходный комментарий" };
    const CLEARED = { ...WITH_COMMENT, comment: null };
    const { api, wrapper } = setup(() => CLEARED);
    const onClose = vi.fn();
    render(<TransactionForm open transaction={WITH_COMMENT} onClose={onClose} />, { wrapper });

    await waitFor(() =>
      expect(screen.getByLabelText("Комментарий")).toHaveValue("Исходный комментарий"),
    );

    await userEvent.clear(screen.getByLabelText("Комментарий"));
    await userEvent.click(screen.getByRole("button", { name: "Сохранить" }));

    await waitFor(() => expect(onClose).toHaveBeenCalled());
    const request = api.requests.find(
      (r) =>
        r.method === "PUT" && r.path === `/api/workspaces/${TEST_WORKSPACE_ID}/transactions/t1`,
    );
    expect(request?.body).toMatchObject({ comment: "" });
  });

  it("успешное редактирование вызывает PUT и закрывает форму", async () => {
    const UPDATED = { ...TRANSACTION, legs: [{ currency_id: "cur2", amount: "30.00" }] };
    const { api, wrapper } = setup(() => UPDATED);
    const onClose = vi.fn();
    render(<TransactionForm open transaction={TRANSACTION} onClose={onClose} />, { wrapper });

    await waitFor(() => expect(screen.getByLabelText("Сумма (RUB)")).toHaveValue("25.00"));
    await userEvent.clear(screen.getByLabelText("Сумма (RUB)"));
    await userEvent.type(screen.getByLabelText("Сумма (RUB)"), "30.00");
    await userEvent.click(screen.getByRole("button", { name: "Сохранить" }));

    await waitFor(() => expect(onClose).toHaveBeenCalled());
    const putRequest = api.requests.find((r) => r.method === "PUT");
    expect(putRequest).toMatchObject({
      method: "PUT",
      path: `/api/workspaces/${TEST_WORKSPACE_ID}/transactions/t1`,
      body: { wallet_id: "w2", category_id: "c2", amount: "30.00" },
    });
    expect(await screen.findByText("Расход обновлён")).toBeInTheDocument();
  });

  it("редактирование: «Удалить» с подтверждением вызывает DELETE и закрывает форму", async () => {
    const { api, wrapper } = setup(() => undefined);
    const onClose = vi.fn();
    render(<TransactionForm open transaction={TRANSACTION} onClose={onClose} />, { wrapper });

    await userEvent.click(screen.getByRole("button", { name: "Удалить" }));
    expect(await screen.findByText("Удалить расход?")).toBeInTheDocument();
    const popup = await screen.findByRole("tooltip");
    await userEvent.click(within(popup).getByRole("button", { name: "Удалить" }));

    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(api.requests).toContainEqual(
      expect.objectContaining({
        method: "DELETE",
        path: `/api/workspaces/${TEST_WORKSPACE_ID}/transactions/t1`,
      }),
    );
  });

  it("редактирование: отмена подтверждения не удаляет и не закрывает форму", async () => {
    const { api, wrapper } = setup(() => undefined);
    const onClose = vi.fn();
    render(<TransactionForm open transaction={TRANSACTION} onClose={onClose} />, { wrapper });

    await userEvent.click(screen.getByRole("button", { name: "Удалить" }));
    const popup = await screen.findByRole("tooltip");
    await userEvent.click(within(popup).getByRole("button", { name: "Отмена" }));

    expect(api.requests.some((r) => r.method === "DELETE")).toBe(false);
    expect(onClose).not.toHaveBeenCalled();
  });

  it("создание: кнопки «Удалить» нет", () => {
    const { wrapper } = setup(() => undefined);
    render(<TransactionForm open onClose={vi.fn()} />, { wrapper });

    expect(screen.queryByRole("button", { name: "Удалить" })).not.toBeInTheDocument();
  });

  it("ошибка валидации по полю остаётся в форме и не закрывает её", async () => {
    const { wrapper } = setup(() => {
      throw new ApiError({
        kind: "validation",
        status: 400,
        fieldErrors: { amount: ["Сумма должна быть положительной"] },
      });
    });
    const onClose = vi.fn();
    render(<TransactionForm open onClose={onClose} />, { wrapper });

    await fillMinimalForm();
    await userEvent.click(screen.getByRole("button", { name: "Создать" }));

    expect(await screen.findByText("Сумма должна быть положительной")).toBeInTheDocument();
    expect(onClose).not.toHaveBeenCalled();
  });

  it("текстовая ошибка бизнес-правила backend показывается toast без падения формы", async () => {
    const { wrapper } = setup(() => {
      throw new ApiError({
        kind: "validation",
        status: 400,
        detail: "Сумма превышает допустимое число знаков для валюты RUB",
      });
    });
    const onClose = vi.fn();
    render(<TransactionForm open onClose={onClose} />, { wrapper });

    await fillMinimalForm();
    await userEvent.click(screen.getByRole("button", { name: "Создать" }));

    expect(
      await screen.findByText(
        "Проверьте заполнение формы: Сумма превышает допустимое число знаков для валюты RUB",
      ),
    ).toBeInTheDocument();
    expect(onClose).not.toHaveBeenCalled();
  });

  it("на телефоне открывается в Drawer", () => {
    const { wrapper } = setup(() => TRANSACTION);
    render(<TransactionForm open onClose={vi.fn()} />, { wrapper });

    expect(document.querySelector(".ant-drawer")).toBeInTheDocument();
    expect(document.querySelector(".ant-modal")).not.toBeInTheDocument();
  });

  it("на широком экране открывается в Modal", () => {
    setMedia(DESKTOP_QUERY, true);
    const { wrapper } = setup(() => TRANSACTION);
    render(<TransactionForm open onClose={vi.fn()} />, { wrapper });

    expect(document.querySelector(".ant-modal")).toBeInTheDocument();
    expect(document.querySelector(".ant-drawer")).not.toBeInTheDocument();
  });
});

it("сохраняет обе суммы и очищает сумму списания при смене кошелька", async () => {
  const { api, wrapper } = setup(() => TRANSACTION, true);
  const onClose = vi.fn();
  render(
    <TransactionForm
      open
      onClose={onClose}
      transaction={{ ...TRANSACTION, auto_topup_amount: "36.00" }}
    />,
    { wrapper },
  );

  const source = await screen.findByLabelText("Сумма списания (USD)");
  expect(source).toHaveValue("36.00");
  await selectOption("Кошелёк", "Наличные");
  expect(screen.queryByLabelText("Сумма списания (USD)")).not.toBeInTheDocument();
  await selectOption("Кошелёк", "Карта");
  const sourceAgain = await screen.findByLabelText("Сумма списания (USD)");
  expect(sourceAgain).toHaveValue("");
  await userEvent.type(sourceAgain, "48");
  await userEvent.click(screen.getByRole("button", { name: "Сохранить" }));
  await waitFor(() => expect(onClose).toHaveBeenCalled());
  expect(api.requests.find((request) => request.method === "PUT")?.body).toMatchObject({
    amount: "25.00",
    auto_topup_amount: "48",
  });
});

it("блокирует сохранение связанного расхода, пока его кошелёк недоступен", () => {
  const { api, wrapper } = setup(() => TRANSACTION);
  render(
    <TransactionForm
      open
      onClose={vi.fn()}
      transaction={{ ...TRANSACTION, wallet_id: "missing", auto_topup_amount: "36.00" }}
    />,
    { wrapper },
  );

  expect(screen.getByRole("button", { name: "Сохранить" })).toBeDisabled();
  expect(api.requests.some((request) => request.method === "PUT")).toBe(false);
});

it("в настольной модалке восстанавливает сумму после открытия ранее скрытой формы", async () => {
  setMedia(DESKTOP_QUERY, true);
  const { wrapper } = setup(() => TRANSACTION, true);
  const onClose = vi.fn();
  const { rerender } = render(<TransactionForm open={false} onClose={onClose} />, { wrapper });
  rerender(
    <TransactionForm
      open
      transaction={{ ...TRANSACTION, auto_topup_amount: "36.00" }}
      onClose={onClose}
    />,
  );

  expect(await screen.findByRole("dialog", { name: "Редактировать расход" })).toHaveClass(
    "ant-modal",
  );
  expect(await screen.findByLabelText("Сумма списания (USD)")).toHaveValue("36.00");
});

describe("TransactionForm: вложения", () => {
  const UPLOADED = {
    id: "file-1",
    filename: "receipt.jpg",
    content_type: "image/jpeg",
    size_bytes: 1200,
    url: "https://cdn.test/receipt.jpg",
    is_image: true,
  };

  it("блокирует сохранение во время загрузки файла и передаёт file_ids при создании", async () => {
    let resolveUpload: (value: unknown) => void = () => {};
    const { api, wrapper } = setup((request) => {
      if (request.path === `/api/workspaces/${TEST_WORKSPACE_ID}/files`) {
        return new Promise((resolve) => {
          resolveUpload = resolve;
        });
      }
      return TRANSACTION;
    });
    const onClose = vi.fn();
    render(<TransactionForm open onClose={onClose} />, { wrapper });

    await fillMinimalForm();
    await userEvent.upload(
      screen.getByLabelText("Прикрепить файл"),
      new File(["img"], "receipt.jpg", { type: "image/jpeg" }),
    );

    const submit = screen.getByRole("button", { name: "Создать" });
    expect(submit).toBeDisabled();

    resolveUpload(UPLOADED);
    await waitFor(() => expect(submit).toBeEnabled());

    await userEvent.click(submit);
    await waitFor(() => expect(onClose).toHaveBeenCalled());

    const postRequest = api.requests.find(
      (r) => r.method === "POST" && r.path === `/api/workspaces/${TEST_WORKSPACE_ID}/transactions`,
    );
    expect(postRequest?.body).toMatchObject({ file_ids: ["file-1"] });
  });

  it("показывает существующие файлы при редактировании и открепляет без DELETE", async () => {
    const existingFiles = [
      UPLOADED,
      {
        id: "file-2",
        filename: "invoice.pdf",
        content_type: "application/pdf",
        size_bytes: 5000,
        url: "https://cdn.test/invoice.pdf",
        is_image: false,
      },
    ];
    const { api, wrapper } = setup(() => TRANSACTION);
    const onClose = vi.fn();
    render(
      <TransactionForm
        open
        onClose={onClose}
        transaction={{ ...TRANSACTION, files: existingFiles }}
      />,
      { wrapper },
    );

    expect(await screen.findByText("invoice.pdf")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Открепить файл invoice.pdf" }));
    expect(screen.queryByText("invoice.pdf")).not.toBeInTheDocument();
    expect(api.requests.filter((r) => r.method === "DELETE")).toHaveLength(0);

    await userEvent.click(screen.getByRole("button", { name: "Сохранить" }));
    await waitFor(() => expect(onClose).toHaveBeenCalled());

    const putRequest = api.requests.find((r) => r.method === "PUT");
    expect(putRequest?.body).toMatchObject({ file_ids: ["file-1"] });
  });

  it("показывает в списке кошельков только кошельки воркспейса без кнопок создания и подключения", async () => {
    const { wrapper } = setup(() => TRANSACTION);
    render(<TransactionForm open onClose={vi.fn()} />, { wrapper });

    await userEvent.click(formControl("Кошелёк"));

    expect(await screen.findByText("Наличные")).toBeInTheDocument();
    expect(screen.getByText("Карта")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Создать кошелёк" })).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Подключить существующий кошелёк" }),
    ).not.toBeInTheDocument();
  });
});

describe("TransactionForm: теги", () => {
  it("выбирает общие подсказки без type, добавляет теги через пробел и отправляет tags", async () => {
    const { api, wrapper } = setup(() => TRANSACTION, false, ["поездка", "обмен"]);
    const onClose = vi.fn();
    render(<TransactionForm open onClose={onClose} />, { wrapper });

    await fillMinimalForm();

    const tagsInput = formControl("Теги");
    await userEvent.click(tagsInput);
    const dropdown = await waitFor(() => {
      const match = [
        ...document.querySelectorAll<HTMLElement>(
          ".ant-select-dropdown:not(.ant-select-dropdown-hidden)",
        ),
      ].at(-1);
      if (!match) throw new Error("Выпадающий список подсказок не открыт");
      return match;
    });
    await userEvent.click(
      dropdown.querySelector('.ant-select-item-option[title="поездка"]') as HTMLElement,
    );
    await userEvent.type(tagsInput, "Кафе ");

    await userEvent.click(screen.getByRole("button", { name: "Создать" }));
    await waitFor(() => expect(onClose).toHaveBeenCalled());

    const tagsRequest = api.requests.find(
      (r) => r.path === `/api/workspaces/${TEST_WORKSPACE_ID}/tags`,
    );
    expect(tagsRequest?.query).toBeUndefined();
    const postRequest = api.requests.find(
      (r) => r.method === "POST" && r.path === `/api/workspaces/${TEST_WORKSPACE_ID}/transactions`,
    );
    expect(postRequest?.body).toMatchObject({ tags: ["поездка", "кафе"] });
  });

  it("показывает ошибку валидации при вводе «#» и не отправляет запрос", async () => {
    const { api, wrapper } = setup(() => TRANSACTION);
    render(<TransactionForm open onClose={vi.fn()} />, { wrapper });

    await fillMinimalForm();
    const tagsInput = formControl("Теги");
    await userEvent.type(tagsInput, "#такси{Enter}");

    await userEvent.click(screen.getByRole("button", { name: "Создать" }));

    expect(await screen.findByText("Теги указываются без символа «#»")).toBeInTheDocument();
    expect(api.requests.some((r) => r.method === "POST")).toBe(false);
  });

  it("отображает серверную ошибку 400 по полю tags рядом с полем", async () => {
    const { wrapper } = setup(() => {
      throw new ApiError({
        kind: "validation",
        status: 400,
        fieldErrors: { tags: ["Некорректный тег"] },
      });
    });
    const onClose = vi.fn();
    render(<TransactionForm open onClose={onClose} />, { wrapper });

    await fillMinimalForm();
    await userEvent.click(screen.getByRole("button", { name: "Создать" }));

    expect(await screen.findByText("Некорректный тег")).toBeInTheDocument();
    expect(onClose).not.toHaveBeenCalled();
  });

  it("при редактировании удаляет последний тег и отправляет tags: []", async () => {
    const { api, wrapper } = setup(() => ({ ...TRANSACTION, tags: [] }));
    const onClose = vi.fn();
    render(
      <TransactionForm
        open
        onClose={onClose}
        transaction={{ ...TRANSACTION, tags: ["разовый"] }}
      />,
      { wrapper },
    );

    const closeIcon = document.querySelector(".ant-tag-close-icon") as HTMLElement;
    expect(closeIcon).toBeInTheDocument();
    await userEvent.click(closeIcon);

    await userEvent.click(screen.getByRole("button", { name: "Сохранить" }));
    await waitFor(() => expect(onClose).toHaveBeenCalled());

    const putRequest = api.requests.find((r) => r.method === "PUT");
    expect(putRequest?.body).toMatchObject({ tags: [] });
  });

  it("«Добавить ещё» очищает поле «Теги» после создания расхода", async () => {
    const { api, wrapper } = setup(() => TRANSACTION);
    render(<TransactionForm open onClose={vi.fn()} />, { wrapper });

    await fillMinimalForm();
    await userEvent.type(formControl("Теги"), "обед ");
    await userEvent.click(screen.getByRole("checkbox", { name: "Добавить ещё" }));
    await userEvent.click(screen.getByRole("button", { name: "Создать" }));

    await waitFor(() =>
      expect(
        api.requests.some(
          (r) =>
            r.method === "POST" && r.path === `/api/workspaces/${TEST_WORKSPACE_ID}/transactions`,
        ),
      ).toBe(true),
    );
    await waitFor(() => expect(document.querySelectorAll(".ant-tag")).toHaveLength(0));
  });
});

describe("Позиции расхода", () => {
  const savedPosition = {
    id: "4357c90a-edc7-4132-9a12-93ad006c99a8",
    name: "Молоко",
    quantity: "2",
    unit: "упак",
    amount: "160.00",
  };

  it("сохраняет ввод при сворачивании, проверяет неполные строки и очищает список для нового расхода", async () => {
    const { api, wrapper } = setup((request) => {
      if (request.path === "/api/expense-position-units")
        return [
          { code: "кг", label: "Килограмм", aliases: ["kilo"], base_code: "кг", factor: "1" },
          { code: "упак", label: "Упаковка", aliases: [], base_code: "упак", factor: "1" },
        ];
      return { ...TRANSACTION, positions: [savedPosition] };
    });
    render(<TransactionForm open onClose={vi.fn()} />, { wrapper });
    await fillMinimalForm();
    await userEvent.click(screen.getByRole("checkbox", { name: "Добавить ещё" }));
    const openPositions = () => userEvent.click(screen.getByRole("button", { name: /^Позиции/ }));
    const addPosition = () =>
      userEvent.click(screen.getByRole("button", { name: "Добавить позицию" }));
    expect(screen.queryByRole("button", { name: "Добавить позицию" })).not.toBeInTheDocument();
    await openPositions();
    await addPosition();
    await addPosition();
    const group = () => within(screen.getByRole("group", { name: "Позиция 2" }));
    await userEvent.type(group().getByLabelText("Наименование"), " Молоко ");
    await openPositions();
    await userEvent.click(screen.getByRole("button", { name: "Создать" }));
    expect(
      await screen.findByText("Введите положительное количество, до 8 знаков после запятой"),
    ).toBeInTheDocument();
    expect(group().getByLabelText("Наименование")).toHaveValue(" Молоко ");
    expect(api.requests.filter(({ method }) => method === "POST")).toHaveLength(0);
    await userEvent.type(group().getByLabelText("Количество"), "2");
    const unitSelect = group().getByRole("combobox", { name: "Единица измерения" });
    await userEvent.click(unitSelect);
    await userEvent.type(unitSelect, "КИЛОГРАММ");
    expect(await screen.findByText("кг — Килограмм")).toBeInTheDocument();
    expect(screen.queryByText("упак — Упаковка")).not.toBeInTheDocument();
    await userEvent.clear(unitSelect);
    await userEvent.type(unitSelect, "KILO");
    await userEvent.click(await screen.findByText("кг — Килограмм"));
    const clearUnit = group().getByRole("button", { name: "Clear" });
    await userEvent.click(clearUnit);
    expect(group().queryByText("кг")).not.toBeInTheDocument();
    await userEvent.click(unitSelect);
    await userEvent.type(unitSelect, "упак");
    await userEvent.click(await screen.findByText("упак — Упаковка"));
    await userEvent.type(group().getByLabelText("Сумма позиции (USD)"), "160");
    await userEvent.click(screen.getByRole("button", { name: "Создать" }));
    await screen.findByText("Расход создан");
    expect(api.requests.find(({ method }) => method === "POST")?.body).toMatchObject({
      amount: "10",
      positions: [{ name: "Молоко", quantity: "2", unit: "упак", amount: "160" }],
    });
    await userEvent.click(screen.getByRole("button", { name: "Позиции" }));
    expect(screen.queryByRole("group", { name: /Позиция/ })).not.toBeInTheDocument();
  });

  it("на смене валюты просит ввести новые суммы, сохраняет ID и позволяет удалить все строки", async () => {
    const legacyPosition = { ...savedPosition, unit: "бобина" };
    const transaction = { ...TRANSACTION, positions: [legacyPosition] };
    const { api, wrapper } = setup((request) => {
      if (request.path === "/api/expense-position-units") {
        throw new ApiError({ kind: "network", status: null });
      }
      return transaction;
    });
    render(<TransactionForm open transaction={transaction} onClose={vi.fn()} />, { wrapper });
    await screen.findByLabelText("Сумма (RUB)");
    await userEvent.click(screen.getByRole("button", { name: "Позиции (1)" }));
    expect(screen.getByText(legacyPosition.unit)).toBeInTheDocument();
    expect(screen.getByLabelText("Сумма позиции (RUB)")).toHaveValue("160.00");
    await selectOption("Кошелёк", "Наличные");
    expect(screen.getByText("Исходная сумма 160 RUB")).toBeInTheDocument();
    expect(screen.getByLabelText("Сумма позиции (USD)")).toHaveValue("");
    await userEvent.click(screen.getByRole("button", { name: "Сохранить" }));
    expect(await screen.findByText("Введите сумму, до 2 знаков после запятой")).toBeInTheDocument();
    expect(api.requests.filter(({ method }) => method === "PUT")).toHaveLength(0);
    await userEvent.type(screen.getByLabelText("Сумма позиции (USD)"), "0");
    await userEvent.click(screen.getByRole("button", { name: "Сохранить" }));
    await screen.findByText("Расход обновлён");
    expect(api.requests.find(({ method }) => method === "PUT")?.body).toMatchObject({
      wallet_id: "w1",
      positions: [{ ...legacyPosition, amount: "0" }],
    });
    await userEvent.click(screen.getByRole("button", { name: "Удалить позицию 1" }));
    await userEvent.click(screen.getByRole("button", { name: "Сохранить" }));
    await waitFor(() =>
      expect(api.requests.filter(({ method }) => method === "PUT")).toHaveLength(2),
    );
    expect(api.requests.filter(({ method }) => method === "PUT").at(-1)?.body).toMatchObject({
      positions: [],
    });
  });

  it("открывает нужную позицию при ошибке сервера, если пустая строка исключена из запроса", async () => {
    const { wrapper } = setup(() => {
      throw new ApiError({
        kind: "validation",
        status: 400,
        fieldErrors: { "positions.0.amount": ["Проверьте стоимость молока"] },
      });
    });
    render(<TransactionForm open onClose={vi.fn()} />, { wrapper });
    await fillMinimalForm();
    await userEvent.click(screen.getByRole("button", { name: "Позиции" }));
    const addPosition = screen.getByRole("button", { name: "Добавить позицию" });
    await userEvent.click(addPosition);
    await userEvent.click(addPosition);
    const group = within(screen.getByRole("group", { name: "Позиция 2" }));
    await userEvent.type(group.getByLabelText("Наименование"), "Молоко");
    await userEvent.type(group.getByLabelText("Количество"), "2");
    await userEvent.type(group.getByLabelText("Сумма позиции (USD)"), "160");
    await userEvent.click(screen.getByRole("button", { name: "Позиции (2)" }));
    await userEvent.click(screen.getByRole("button", { name: "Создать" }));
    await waitFor(() => {
      const reopenedGroup = within(screen.getByRole("group", { name: "Позиция 2" }));
      expect(reopenedGroup.getByText("Проверьте стоимость молока")).toBeInTheDocument();
    });
  });
});
