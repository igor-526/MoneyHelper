import { Badge, Button, Flex, Input, Typography } from "antd";
import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Icon, PageTabs } from "@/shared/ui";
import { OperationFiltersPopup } from "./OperationFiltersPopup";
import {
  countActiveFilters,
  EMPTY_OPERATION_FILTERS,
  type OperationFiltersState,
} from "./operationFilters";
import { findOperationKind, OPERATION_KINDS } from "./operationKinds";

const TAB_PARAM = "tab";

export function TransactionsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const kind = findOperationKind(searchParams.get(TAB_PARAM));
  // Фильтры и страница хранятся по вкладкам: при переключении состояние каждой вкладки сохраняется.
  const [filtersByTab, setFiltersByTab] = useState<Record<string, OperationFiltersState>>({});
  const [pageByTab, setPageByTab] = useState<Record<string, number>>({});
  const [filtersOpen, setFiltersOpen] = useState(false);

  const filtersOf = (key: string) => filtersByTab[key] ?? EMPTY_OPERATION_FILTERS;
  const pageOf = (key: string) => pageByTab[key] ?? 1;
  const activeCount = countActiveFilters(filtersOf(kind.key));

  const updateFilters = (key: string, next: OperationFiltersState) => {
    setFiltersByTab((prev) => ({ ...prev, [key]: next }));
    setPageByTab((prev) => ({ ...prev, [key]: 1 }));
  };

  return (
    <Flex vertical gap={16}>
      <Typography.Title level={3} style={{ margin: 0 }}>
        Операции
      </Typography.Title>
      <Flex gap={8} align="center">
        <Input
          aria-label="Поиск по описанию"
          placeholder="Поиск по описанию"
          maxLength={1000}
          allowClear
          value={filtersOf(kind.key).commentQuery ?? ""}
          onChange={(event) =>
            updateFilters(kind.key, { ...filtersOf(kind.key), commentQuery: event.target.value })
          }
        />
        <Badge count={activeCount} size="small">
          <Button
            aria-label="Фильтры"
            icon={<Icon name="funnel" />}
            onClick={() => setFiltersOpen(true)}
          />
        </Badge>
      </Flex>
      <PageTabs
        ariaLabel="Тип операции"
        options={OPERATION_KINDS.map((item) => ({ value: item.key, label: item.label }))}
        value={kind.key}
        onChange={(key) => setSearchParams({ [TAB_PARAM]: key }, { replace: true })}
      />
      <kind.Panel
        key={kind.key}
        filters={filtersOf(kind.key)}
        page={pageOf(kind.key)}
        onPageChange={(page) => setPageByTab((prev) => ({ ...prev, [kind.key]: page }))}
      />
      <OperationFiltersPopup
        open={filtersOpen}
        onClose={() => setFiltersOpen(false)}
        value={filtersOf(kind.key)}
        categoryType={kind.categoryType}
        onApply={(next) => updateFilters(kind.key, next)}
      />
    </Flex>
  );
}
