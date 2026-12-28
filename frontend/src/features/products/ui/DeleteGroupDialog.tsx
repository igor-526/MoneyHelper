import { Button, Flex, Typography } from "antd";
import { AdaptiveDialog } from "./AdaptiveDialog";
import { useDeleteProductGroup } from "@/features/products/hooks/useProductMutations";
import { useToast } from "@/hooks/useToast";
import type { ProductGroup } from "@/types/api/products";

export function DeleteGroupDialog({
  group,
  onClose,
  onDeleted,
}: {
  group: ProductGroup | null;
  onClose: () => void;
  onDeleted: () => void;
}) {
  const toast = useToast();
  const deleteGroup = useDeleteProductGroup();
  const count = group ? group.product_count + group.group_count : 0;

  return (
    <AdaptiveDialog open={group !== null} title="Удалить группу?" onClose={onClose}>
      <Flex vertical gap={12}>
        <Typography.Text>
          Удалить группу «{group?.name}»? В группе {count} элементов. Товары и подгруппы сохранятся.
        </Typography.Text>
        <Button
          danger
          type="primary"
          block
          loading={deleteGroup.isPending}
          onClick={() => {
            if (!group) return;
            deleteGroup.mutate(group.id, {
              onSuccess: () => {
                toast.success("Группа удалена");
                onDeleted();
              },
            });
          }}
        >
          Удалить
        </Button>
        <Button block onClick={onClose}>
          Отмена
        </Button>
      </Flex>
    </AdaptiveDialog>
  );
}
