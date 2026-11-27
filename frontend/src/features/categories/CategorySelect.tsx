import { Select, type SelectProps } from "antd";
import { categoryOptions, categoryParentOptions, type CategoryOption } from "./categoryTree";
import type { Category } from "./Category";

interface CategorySelectProps extends SelectProps<string, CategoryOption> {
  categories: Category[];
  withRoot?: boolean;
  editedCategoryId?: string;
}

export function CategorySelect({
  categories,
  withRoot,
  editedCategoryId,
  ...props
}: CategorySelectProps) {
  const options = withRoot
    ? [
        { value: "", label: "Без родителя", depth: 0 },
        ...categoryParentOptions(categories, editedCategoryId),
      ]
    : categoryOptions(categories);
  return (
    <Select
      showSearch={{ optionFilterProp: "label" }}
      {...props}
      options={options}
      optionRender={({ data }) => (
        <span style={{ display: "block", paddingInlineStart: Math.min(data.depth, 4) * 8 }}>
          {data.label}
        </span>
      )}
    />
  );
}
