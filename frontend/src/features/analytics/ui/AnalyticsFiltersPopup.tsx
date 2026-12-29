import { Button, Flex, Tag, Typography } from "antd";
import { useState } from "react";
import { useSelectedProductLabels } from "@/features/analytics/hooks/useSelectedProductLabels";
import { useCategories } from "@/features/categories/hooks/useCategories";
import { ProductGroupPicker } from "@/features/products/ui";
import { useTags } from "@/features/tags/hooks/useTags";
import { useWallets } from "@/features/wallets/hooks/useWallets";
import {
  type AnalyticsFilterState,
  EMPTY_ANALYTICS_FILTERS,
} from "@/lib/analytics/analyticsFilters";
import { categoryOptions } from "@/lib/categories/categoryTree";
import { buildTagFilterOptions, fromTagSelectValue, toTagSelectValue } from "@/lib/tagFilter";
import type { AnalyticsDirection } from "@/types/api/analytics";
import { FiltersDialog, Icon } from "@/ui";
import { FilterMultiSelect } from "@/ui/FilterMultiSelect";

const MAX_VISIBLE_SELECTION = 3;

export interface AnalyticsFiltersPopupProps {
  open: boolean;
  onClose: () => void;
  value: AnalyticsFilterState;
  categoryType: AnalyticsDirection;
  showProducts?: boolean;
  onApply: (value: AnalyticsFilterState) => void;
}

type FiltersFormProps = Omit<AnalyticsFiltersPopupProps, "open">;

function ProductFilterField({
  productIds,
  groupIds,
  onChange,
  onOpenPicker,
}: {
  productIds: string[];
  groupIds: string[];
  onChange: (next: { productIds?: string[]; productGroupIds?: string[] }) => void;
  onOpenPicker: () => void;
}) {
  const labels = useSelectedProductLabels(productIds, groupIds);
  const visible = labels.slice(0, MAX_VISIBLE_SELECTION);
  const hidden = labels.length - visible.length;

  return (
    <Flex vertical gap={8}>
      <Typography.Text>Товар</Typography.Text>
      <Button
        block
        aria-label="Товар"
        style={{ minHeight: 44, height: "auto", justifyContent: "flex-start", paddingBlock: 8 }}
        onClick={onOpenPicker}
      >
        {labels.length === 0 ? (
          <Typography.Text type="secondary">Не выбрано</Typography.Text>
        ) : (
          <Flex wrap gap={4} style={{ minWidth: 0, maxWidth: "100%" }}>
            {visible.map((item) => (
              <Tag
                key={`${item.kind}-${item.id}`}
                closable
                title={item.name}
                style={{
                  maxWidth: "100%",
                  marginInlineEnd: 0,
                  whiteSpace: "normal",
                  overflowWrap: "anywhere",
                  textAlign: "left",
                }}
                onClose={(event) => {
                  event.preventDefault();
                  event.stopPropagation();
                  if (item.kind === "product") {
                    const next = productIds.filter((id) => id !== item.id);
                    onChange({
                      productIds: next.length > 0 ? next : undefined,
                      productGroupIds: groupIds.length > 0 ? groupIds : undefined,
                    });
                  } else {
                    const next = groupIds.filter((id) => id !== item.id);
                    onChange({
                      productIds: productIds.length > 0 ? productIds : undefined,
                      productGroupIds: next.length > 0 ? next : undefined,
                    });
                  }
                }}
              >
                {item.kind === "group" ? <Icon name="folder-input" label="Группа" /> : null}{" "}
                {item.name}
              </Tag>
            ))}
            {hidden > 0 ? <Typography.Text type="secondary">и ещё {hidden}</Typography.Text> : null}
          </Flex>
        )}
      </Button>
    </Flex>
  );
}

function FiltersSession({
  onClose,
  value,
  categoryType,
  showProducts = false,
  onApply,
}: FiltersFormProps) {
  const [draft, setDraft] = useState(value);
  const [pickerOpen, setPickerOpen] = useState(false);
  const { data: wallets = [] } = useWallets();
  const { data: categories = [] } = useCategories(categoryType);
  const { data: availableTags = [] } = useTags(categoryType);

  const apply = (next: AnalyticsFilterState) => {
    onApply(next);
    onClose();
  };

  return (
    <>
      <FiltersDialog open onClose={onClose}>
        <Flex vertical gap={12}>
          <FilterMultiSelect
            label="Кошелёк"
            value={draft.walletIds}
            options={wallets.map((wallet) => ({ value: wallet.id, label: wallet.name }))}
            onChange={(walletIds) =>
              setDraft({ ...draft, walletIds: walletIds.length > 0 ? walletIds : undefined })
            }
          />
          <FilterMultiSelect
            label="Категория"
            value={draft.categoryIds}
            options={categoryOptions(categories)}
            onChange={(categoryIds) =>
              setDraft({ ...draft, categoryIds: categoryIds.length > 0 ? categoryIds : undefined })
            }
          />
          <FilterMultiSelect
            label="Теги"
            value={toTagSelectValue(draft)}
            options={buildTagFilterOptions(availableTags)}
            onChange={(selected) => {
              const nextTags = fromTagSelectValue(selected);
              setDraft({ ...draft, tags: nextTags.tags, untagged: nextTags.untagged });
            }}
          />
          {showProducts ? (
            <ProductFilterField
              productIds={draft.productIds ?? []}
              groupIds={draft.productGroupIds ?? []}
              onChange={(next) => setDraft({ ...draft, ...next })}
              onOpenPicker={() => setPickerOpen(true)}
            />
          ) : null}
          <Flex gap={8}>
            <Button block onClick={() => apply(EMPTY_ANALYTICS_FILTERS)}>
              Сбросить
            </Button>
            <Button type="primary" block onClick={() => apply(draft)}>
              Применить
            </Button>
          </Flex>
        </Flex>
      </FiltersDialog>
      {showProducts ? (
        <ProductGroupPicker
          open={pickerOpen}
          title="Товары и группы"
          selectable="products-and-groups"
          allowCreateGroup={false}
          allowEmpty
          initialProductIds={draft.productIds ?? []}
          initialGroupIds={draft.productGroupIds ?? []}
          onClose={() => setPickerOpen(false)}
          onConfirm={(selection) => {
            setDraft({
              ...draft,
              productIds: selection.productIds.length > 0 ? selection.productIds : undefined,
              productGroupIds: selection.groupIds.length > 0 ? selection.groupIds : undefined,
            });
            setPickerOpen(false);
          }}
        />
      ) : null}
    </>
  );
}

/** Окно фильтров аналитики: изменения применяются только кнопкой «Применить». */
export function AnalyticsFiltersPopup({ open, ...formProps }: AnalyticsFiltersPopupProps) {
  return open ? <FiltersSession {...formProps} /> : null;
}
