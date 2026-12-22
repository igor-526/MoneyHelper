import { Button, Flex } from "antd";
import { useState } from "react";
import { useCategories } from "@/features/categories/hooks/useCategories";
import { useTags } from "@/features/tags/hooks/useTags";
import { useWallets } from "@/features/wallets/hooks/useWallets";
import { categoryOptions } from "@/lib/categories/categoryTree";
import { buildTagFilterOptions, fromTagSelectValue, toTagSelectValue } from "@/lib/tagFilter";
import {
  EMPTY_OPERATION_FILTERS,
  type OperationFiltersState,
} from "@/lib/transactions/operationFilters";
import type { CategoryType } from "@/types/api/categories";
import { FiltersDialog } from "@/ui";
import { FilterMultiSelect } from "@/ui/FilterMultiSelect";
import { MobileDateRange } from "@/ui/MobileDateRange";

export interface OperationFiltersPopupProps {
  open: boolean;
  onClose: () => void;
  value: OperationFiltersState;
  /** `undefined` — у вкладки нет категорий, фильтр категории не показывается. */
  categoryType: CategoryType | undefined;
  onApply: (value: OperationFiltersState) => void;
}

type FiltersFormProps = Omit<OperationFiltersPopupProps, "open">;

/** Черновик фильтров: форма создаётся заново при каждом открытии окна, поэтому стартует с применённых значений. */
function FiltersForm({ onClose, value, categoryType, onApply }: FiltersFormProps) {
  const [draft, setDraft] = useState(value);
  const { data: wallets = [] } = useWallets();
  const { data: categories = [] } = useCategories(categoryType);
  const { data: availableTags = [] } = useTags(categoryType, categoryType !== undefined);

  const apply = (next: OperationFiltersState) => {
    onApply(next);
    onClose();
  };

  return (
    <Flex vertical gap={12}>
      <FilterMultiSelect
        label="Кошелёк"
        value={draft.walletIds}
        options={wallets.map((wallet) => ({ value: wallet.id, label: wallet.name }))}
        onChange={(walletIds) =>
          setDraft({ ...draft, walletIds: walletIds.length > 0 ? walletIds : undefined })
        }
      />
      {categoryType !== undefined ? (
        <>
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
        </>
      ) : null}
      <MobileDateRange
        value={draft.dateRange}
        onChange={(dateRange) => setDraft({ ...draft, dateRange })}
      />
      <Flex gap={8}>
        <Button block onClick={() => apply(EMPTY_OPERATION_FILTERS)}>
          Сбросить
        </Button>
        <Button type="primary" block onClick={() => apply(draft)}>
          Применить
        </Button>
      </Flex>
    </Flex>
  );
}

/** Окно фильтров вкладки: изменения применяются только кнопкой «Применить». */
export function OperationFiltersPopup({ open, ...formProps }: OperationFiltersPopupProps) {
  return (
    <FiltersDialog open={open} onClose={formProps.onClose}>
      <FiltersForm {...formProps} />
    </FiltersDialog>
  );
}
