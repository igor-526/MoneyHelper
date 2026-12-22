import { Badge, Button, Flex, Input, Typography } from "antd";
import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { OperationFiltersPopup } from "@/features/transactions/ui/OperationFiltersPopup";
import { findOperationKind, OPERATION_KINDS } from "@/features/transactions/ui/operationKinds";
import {
  countActiveFilters,
  EMPTY_OPERATION_FILTERS,
  hasUrlFilterParams,
  type OperationFiltersState,
  parseOperationFiltersFromUrl,
  URL_FILTER_PARAMS,
} from "@/lib/transactions/operationFilters";
import { Icon, PageTabs } from "@/ui";

const TAB_PARAM = "tab";

function buildUrlFilterKey(tabKey: string, searchParams: URLSearchParams): string {
  if (!hasUrlFilterParams(searchParams)) return "";
  return [
    tabKey,
    ...URL_FILTER_PARAMS.map((param) => `${param}=${searchParams.get(param) ?? "\0"}`),
  ].join("&");
}

export function TransactionsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const kind = findOperationKind(searchParams.get(TAB_PARAM));
  const urlFilterKey = buildUrlFilterKey(kind.key, searchParams);
  const [lastUrlFilterKey, setLastUrlFilterKey] = useState(urlFilterKey);
  // Фильтры и страница хранятся по вкладкам: при переключении состояние каждой вкладки сохраняется.
  const [filtersByTab, setFiltersByTab] = useState<Record<string, OperationFiltersState>>(() =>
    hasUrlFilterParams(searchParams)
      ? { [kind.key]: parseOperationFiltersFromUrl(searchParams) }
      : {},
  );
  const [pageByTab, setPageByTab] = useState<Record<string, number>>({});
  const [filtersOpen, setFiltersOpen] = useState(false);

  if (urlFilterKey !== lastUrlFilterKey) {
    setLastUrlFilterKey(urlFilterKey);
    if (urlFilterKey !== "") {
      setFiltersByTab((prev) => ({
        ...prev,
        [kind.key]: parseOperationFiltersFromUrl(searchParams),
      }));
      setPageByTab((prev) => ({ ...prev, [kind.key]: 1 }));
    }
  }

  const filtersOf = (key: string) => filtersByTab[key] ?? EMPTY_OPERATION_FILTERS;
  const pageOf = (key: string) => pageByTab[key] ?? 1;
  const activeCount = countActiveFilters(filtersOf(kind.key));

  const updateFilters = (key: string, next: OperationFiltersState) => {
    setFiltersByTab((prev) => ({ ...prev, [key]: next }));
    setPageByTab((prev) => ({ ...prev, [key]: 1 }));
    if (hasUrlFilterParams(searchParams)) {
      const nextParams = new URLSearchParams(searchParams);
      for (const param of URL_FILTER_PARAMS) {
        nextParams.delete(param);
      }
      setSearchParams(nextParams, { replace: true });
    }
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
