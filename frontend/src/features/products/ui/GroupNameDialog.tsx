import { Button, Flex, Form, Input } from "antd";
import { useEffect } from "react";
import { AdaptiveDialog } from "./AdaptiveDialog";
import {
  useCreateProductGroup,
  useRenameProductGroup,
} from "@/features/products/hooks/useProductMutations";
import { useToast } from "@/hooks/useToast";
import { applyFieldErrors, resolveErrorMessage, toApiError } from "@/lib/errors";

const NAME_LIMIT = 100;
const KNOWN_FIELDS = ["name"] as const;

export type GroupNameRequest =
  { kind: "create"; parentIds: string[] } | { kind: "rename"; id: string; name: string };

export function GroupNameDialog({
  request,
  onClose,
}: {
  request: GroupNameRequest | null;
  onClose: () => void;
}) {
  const [form] = Form.useForm<{ name: string }>();
  const toast = useToast();
  const createGroup = useCreateProductGroup();
  const renameGroup = useRenameProductGroup();
  const pending = createGroup.isPending || renameGroup.isPending;
  const open = request !== null;

  useEffect(() => {
    if (!request) return;
    form.setFieldsValue({ name: request.kind === "rename" ? request.name : "" });
  }, [request, form]);

  const report = (error: unknown) => {
    const apiError = toApiError(error);
    if (apiError.kind === "validation") {
      const { byField, toastMessage } = applyFieldErrors(apiError, KNOWN_FIELDS);
      for (const [name, errors] of Object.entries(byField)) {
        form.setFields([{ name: name as "name", errors }]);
      }
      toast.error(toastMessage);
      return;
    }
    if (apiError.kind === "conflict") {
      const message = apiError.detail ?? "Группа с таким названием уже существует";
      form.setFields([{ name: "name", errors: [message] }]);
      toast.error(message);
      return;
    }
    toast.error(resolveErrorMessage(apiError));
  };

  const submit = (values: { name: string }) => {
    if (!request) return;
    const name = values.name.trim();
    const onSuccess = () => {
      toast.success(request.kind === "rename" ? "Группа переименована" : "Группа создана");
      onClose();
    };
    if (request.kind === "rename") {
      renameGroup.mutate({ id: request.id, values: { name } }, { onSuccess, onError: report });
    } else {
      createGroup.mutate({ name, parent_ids: request.parentIds }, { onSuccess, onError: report });
    }
  };

  return (
    <AdaptiveDialog
      open={open}
      title={request?.kind === "rename" ? "Переименовать группу" : "Создать группу"}
      onClose={onClose}
    >
      <Form form={form} layout="vertical" onFinish={submit} disabled={pending}>
        <Form.Item
          name="name"
          label="Название"
          rules={[{ required: true, whitespace: true, message: "Введите название" }]}
        >
          <Input maxLength={NAME_LIMIT} />
        </Form.Item>
        <Flex vertical gap={8}>
          <Button type="primary" htmlType="submit" block loading={pending}>
            {request?.kind === "rename" ? "Сохранить" : "Создать"}
          </Button>
          <Button block onClick={onClose}>
            Отмена
          </Button>
        </Flex>
      </Form>
    </AdaptiveDialog>
  );
}
