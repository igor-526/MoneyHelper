import { Button, Flex } from "antd";
import { useState } from "react";
import { useCategories } from "@/features/categories/hooks/useCategories";
import { useTags } from "@/features/tags/hooks/useTags";
import { useWallets } from "@/features/wallets/hooks/useWallets";
import {
  type AnalyticsFilterState,
  EMPTY_ANALYTICS_FILTERS,
} from "@/lib/analytics/analyticsFilters";
import { categoryOptions } from "@/lib/categories/categoryTree";
import { buildTagFilterOptions, fromTagSelectValue, toTagSelectValue } from "@/lib/tagFilter";
import type { AnalyticsDirection } from "@/types/api/analytics";
import { FiltersDialog } from "@/ui";
import { FilterMultiSelect } from "@/ui/FilterMultiSelect";

export interface AnalyticsFiltersPopupProps {
  open: boolean;
  onClose: () => void;
  value: AnalyticsFilterState;
  categoryType: AnalyticsDirection;
  onApply: (value: AnalyticsFilterState) => void;
}

type FiltersFormProps = Omit<AnalyticsFiltersPopupProps, "open">;

/** Черновик фильтров: форма создаётся заново при каждом открытии окна, поэтому стартует с применённых значений. */
function FiltersForm({ onClose, value, categoryType, onApply }: FiltersFormProps) {
  const [draft, setDraft] = useState(value);
  const { data: wallets = [] } = useWallets();
  const { data: categories = [] } = useCategories(categoryType);
  const { data: availableTags = [] } = useTags(categoryType);

  const apply = (next: AnalyticsFilterState) => {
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
      <Flex gap={8}>
        <Button block onClick={() => apply(EMPTY_ANALYTICS_FILTERS)}>
          Сбросить
        </Button>
        <Button type="primary" block onClick={() => apply(draft)}>
          Применить
        </Button>
      </Flex>
    </Flex>
  );
}

/** Окно фильтров аналитики: изменения применяются только кнопкой «Применить». */
export function AnalyticsFiltersPopup({ open, ...formProps }: AnalyticsFiltersPopupProps) {
  return (
    <FiltersDialog open={open} onClose={formProps.onClose}>
      <FiltersForm {...formProps} />
    </FiltersDialog>
  );
}
