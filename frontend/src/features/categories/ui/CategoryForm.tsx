import { Button, Drawer, Form, Input, Modal, Segmented } from "antd";
import { useEffect } from "react";
import { CategorySelect } from "./CategorySelect";
import { useCategories } from "@/features/categories/hooks/useCategories";
import { useCreateCategory } from "@/features/categories/hooks/useCreateCategory";
import { useUpdateCategory } from "@/features/categories/hooks/useUpdateCategory";
import { useIsMobile } from "@/hooks/useIsMobile";
import { useToast } from "@/hooks/useToast";
import { applyFieldErrors, resolveErrorMessage, toApiError } from "@/lib/errors";
import type { Category, CategoryFormValues, CategoryType } from "@/types/api/categories";
import { IconPicker } from "@/ui";

export interface CategoryFormProps {
  open: boolean;
  onClose: () => void;
  /** Тип по умолчанию для новой категории (текущий фильтр списка, если он не «все»). Игнорируется при редактировании. */
  defaultType?: CategoryType;
  /** `undefined` — форма создания; заданная `Category` — форма редактирования, поля предзаполняются её значениями. */
  category?: Category;
}

const KNOWN_FIELDS = ["type", "name", "icon", "parent_id", "ai_description"] as const;
const NAME_CONFLICT_MESSAGE = "Категория с таким названием уже существует в этом типе";
const DUPLICATE_CATEGORY_DETAIL =
  "Категория с таким названием уже существует среди категорий этого типа";

const TYPE_OPTIONS = [
  { label: "Доход", value: "income" },
  { label: "Расход", value: "expense" },
];

/** Один компонент для создания и редактирования категории (design.md, раздел «CategoryForm»). */
export function CategoryForm({ open, onClose, defaultType, category }: CategoryFormProps) {
  const [form] = Form.useForm<CategoryFormValues>();
  const isMobile = useIsMobile();
  const toast = useToast();
  const createCategory = useCreateCategory();
  const updateCategory = useUpdateCategory();
  const mutation = category ? updateCategory : createCategory;

  const type = Form.useWatch("type", form) ?? category?.type ?? defaultType ?? "income";
  const { data: availableParents = [] } = useCategories(type, open);

  useEffect(() => {
    if (!open) return;
    if (category) {
      form.setFieldsValue({
        type: category.type,
        name: category.name,
        icon: category.icon,
        parent_id: category.parent_id ?? undefined,
        ai_description: category.ai_description ?? undefined,
      });
    } else {
      form.setFieldsValue({
        type: defaultType ?? "income",
        name: "",
        icon: undefined,
        parent_id: undefined,
        ai_description: undefined,
      });
    }
  }, [open, category, defaultType, form]);

  const handleSubmit = (values: CategoryFormValues) => {
    const { parent_id, ai_description, ...categoryValues } = values;
    const withDescription = { ...categoryValues, ai_description: ai_description?.trim() || null };
    const payload =
      parent_id || category?.parent_id
        ? { ...withDescription, parent_id: parent_id || null }
        : withDescription;
    const onError = (submitError: unknown) => {
      const apiError = toApiError(submitError);

      if (apiError.kind === "validation") {
        const { byField, toastMessage } = applyFieldErrors(apiError, KNOWN_FIELDS);
        for (const [name, errors] of Object.entries(byField)) {
          form.setFields([{ name: name as keyof CategoryFormValues, errors }]);
        }
        toast.error(toastMessage);
        return;
      }
      if (apiError.kind === "conflict" && apiError.detail === DUPLICATE_CATEGORY_DETAIL) {
        form.setFields([{ name: "name", errors: [NAME_CONFLICT_MESSAGE] }]);
        toast.error(DUPLICATE_CATEGORY_DETAIL);
        return;
      }
      toast.error(resolveErrorMessage(apiError));
    };

    const onSuccess = () => {
      toast.success(category ? "Категория обновлена" : "Категория создана");
      onClose();
    };

    if (category) {
      updateCategory.mutate({ id: category.id, values: payload }, { onSuccess, onError });
    } else {
      createCategory.mutate(payload, { onSuccess, onError });
    }
  };

  const title = category ? "Редактировать категорию" : "Создать категорию";
  const content = (
    <Form form={form} layout="vertical" onFinish={handleSubmit} disabled={mutation.isPending}>
      <Form.Item name="type" label="Тип" rules={[{ required: true, message: "Выберите тип" }]}>
        <Segmented
          aria-label="Тип"
          options={TYPE_OPTIONS}
          onChange={() => form.setFieldValue("parent_id", undefined)}
        />
      </Form.Item>
      <Form.Item
        name="name"
        label="Название"
        rules={[{ required: true, message: "Введите название" }]}
      >
        <Input maxLength={100} />
      </Form.Item>
      <Form.Item name="parent_id" label="Родительская категория">
        <CategorySelect
          categories={availableParents}
          withRoot
          editedCategoryId={category?.id}
          placeholder="Без родителя"
        />
      </Form.Item>
      <Form.Item
        name="icon"
        label="Иконка"
        rules={[{ required: true, message: "Выберите иконку" }]}
      >
        {/* `value`/`onChange` — заглушка для типов; Form.Item подставляет настоящие через cloneElement. */}
        <IconPicker value={undefined} onChange={() => {}} />
      </Form.Item>
      {type === "expense" && (
        <Form.Item
          name="ai_description"
          label="Описание для ИИ"
          extra="Подсказка для распознавания чеков, например «молоко, сыр, мясо»."
        >
          <Input.TextArea maxLength={500} showCount autoSize={{ minRows: 2, maxRows: 5 }} />
        </Form.Item>
      )}
      <Form.Item style={{ marginBottom: 0 }}>
        <Button type="primary" htmlType="submit" block loading={mutation.isPending}>
          {category ? "Сохранить" : "Создать"}
        </Button>
      </Form.Item>
    </Form>
  );

  return isMobile ? (
    <Drawer placement="bottom" size="80vh" open={open} onClose={onClose} title={title}>
      {content}
    </Drawer>
  ) : (
    <Modal open={open} onCancel={onClose} footer={null} width={960} title={title} destroyOnHidden>
      {content}
    </Modal>
  );
}
