import { Button, Card, Flex, Popconfirm, Tag, Tooltip } from "antd";
import { CategoryPath } from "./CategoryPath";
import { useDeleteCategory } from "@/features/categories/hooks/useDeleteCategory";
import type { Category, CategoryType } from "@/types/api/categories";
import { Icon } from "@/ui";

export interface CategoryCardProps {
  category: Category;
  path?: string[];
  onEdit: (category: Category) => void;
}

const TYPE_TAG: Record<CategoryType, { label: string; short: string; color: "success" | "error" }> =
  {
    income: { label: "Доход", short: "Д", color: "success" },
    expense: { label: "Расход", short: "Р", color: "error" },
  };

export function CategoryCard({ category, path = [category.name], onEdit }: CategoryCardProps) {
  const deleteCategory = useDeleteCategory();
  const typeTag = TYPE_TAG[category.type];

  return (
    <Card size="small" styles={{ body: { paddingBlock: 4 } }}>
      <Flex align="center" gap={8}>
        <Icon name={category.icon} />
        <CategoryPath path={path} />
        <Tag color={typeTag.color} title={typeTag.label} style={{ marginInlineEnd: 0 }}>
          {typeTag.short}
        </Tag>
        <Tooltip title="Редактировать">
          <Button
            aria-label="Редактировать"
            icon={<Icon name="pencil" size={16} />}
            type="text"
            onClick={() => onEdit(category)}
          />
        </Tooltip>
        <Popconfirm
          title={`Удалить категорию «${category.name}»?`}
          okText="Удалить"
          okType="danger"
          cancelText="Отмена"
          onConfirm={() => deleteCategory.mutate(category.id)}
        >
          <Button
            aria-label="Удалить"
            title="Удалить"
            icon={<Icon name="trash-2" size={16} />}
            type="text"
            danger
            loading={deleteCategory.isPending}
          />
        </Popconfirm>
      </Flex>
    </Card>
  );
}
