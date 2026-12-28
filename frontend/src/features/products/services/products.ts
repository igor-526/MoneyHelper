import { z } from "zod";
import {
  dateTimeSchema,
  emptySchema,
  idSchema,
  moneySchema,
  pageSchema,
  parseResponse,
} from "@/lib/apiSchemas";
import type { ApiClient } from "@/types/ApiClient";
import type { Page } from "@/types/Page";
import type {
  ForbiddenParents,
  Product,
  ProductDetail,
  ProductGroup,
  ProductGroupCreate,
  ProductGroupDetail,
  ProductGroupLinksAdd,
  ProductGroupLinksDelete,
  ProductGroupRename,
} from "@/types/api/products";

const productSchema = z.object({
  id: idSchema,
  name: z.string(),
  purchase_count: z.int().nonnegative(),
  last_purchase_date: dateTimeSchema.nullable(),
  last_amount: moneySchema.nullable(),
  last_quantity: moneySchema.nullable(),
  last_unit: z.string().nullable(),
  last_currency_code: z.string().min(1).nullable(),
  group_count: z.int().nonnegative(),
}) satisfies z.ZodType<Product>;

const productGroupRefSchema = z.object({
  id: idSchema,
  name: z.string(),
});

const productDetailSchema = productSchema.extend({
  groups: z.array(productGroupRefSchema),
}) satisfies z.ZodType<ProductDetail>;

const productGroupSchema = z.object({
  id: idSchema,
  name: z.string(),
  product_count: z.int().nonnegative(),
  group_count: z.int().nonnegative(),
  parent_count: z.int().nonnegative(),
}) satisfies z.ZodType<ProductGroup>;

const productGroupDetailSchema = productGroupSchema.extend({
  parents: z.array(productGroupRefSchema),
  groups: z.array(productGroupSchema),
  products: z.array(productSchema),
}) satisfies z.ZodType<ProductGroupDetail>;

const forbiddenParentsSchema = z.object({
  ids: z.array(idSchema),
}) satisfies z.ZodType<ForbiddenParents>;

const productPageSchema = pageSchema(productSchema) satisfies z.ZodType<Page<Product>>;
const productGroupPageSchema = pageSchema(productGroupSchema) satisfies z.ZodType<
  Page<ProductGroup>
>;

export const PRODUCT_PAGE_SIZE = 20;

export interface ProductListParams {
  search?: string;
  ungrouped?: boolean;
  groupId?: string;
  limit: number;
  offset: number;
}

export interface ProductGroupListParams {
  search?: string;
  root?: boolean;
  parentId?: string;
  limit: number;
  offset: number;
}

function listQuery(params: ProductListParams | ProductGroupListParams) {
  return {
    search: params.search || undefined,
    limit: params.limit,
    offset: params.offset,
  };
}

export async function listProducts(
  api: ApiClient,
  workspaceId: string,
  params: ProductListParams,
  signal: AbortSignal,
) {
  return parseResponse(
    productPageSchema,
    await api.get(`/api/workspaces/${workspaceId}/products`, {
      query: {
        ...listQuery(params),
        ungrouped: params.ungrouped || undefined,
        group_id: params.groupId,
      },
      signal,
    }),
  );
}

export async function getProduct(
  api: ApiClient,
  workspaceId: string,
  productId: string,
  signal: AbortSignal,
) {
  return parseResponse(
    productDetailSchema,
    await api.get(`/api/workspaces/${workspaceId}/products/${productId}`, { signal }),
  );
}

export async function listProductGroups(
  api: ApiClient,
  workspaceId: string,
  params: ProductGroupListParams,
  signal: AbortSignal,
) {
  return parseResponse(
    productGroupPageSchema,
    await api.get(`/api/workspaces/${workspaceId}/product-groups`, {
      query: {
        ...listQuery(params),
        root: params.root || undefined,
        parent_id: params.parentId,
      },
      signal,
    }),
  );
}

export async function getProductGroup(
  api: ApiClient,
  workspaceId: string,
  groupId: string,
  signal: AbortSignal,
) {
  return parseResponse(
    productGroupDetailSchema,
    await api.get(`/api/workspaces/${workspaceId}/product-groups/${groupId}`, { signal }),
  );
}

export async function getForbiddenParents(
  api: ApiClient,
  workspaceId: string,
  groupId: string,
  signal: AbortSignal,
) {
  return parseResponse(
    forbiddenParentsSchema,
    await api.get(`/api/workspaces/${workspaceId}/product-groups/${groupId}/forbidden-parents`, {
      signal,
    }),
  );
}

export async function createProductGroup(
  api: ApiClient,
  workspaceId: string,
  values: ProductGroupCreate,
) {
  return parseResponse(
    productGroupSchema,
    await api.post(`/api/workspaces/${workspaceId}/product-groups`, values),
  );
}

export async function renameProductGroup(
  api: ApiClient,
  workspaceId: string,
  id: string,
  values: ProductGroupRename,
) {
  return parseResponse(
    productGroupSchema,
    await api.patch(`/api/workspaces/${workspaceId}/product-groups/${id}`, values),
  );
}

export async function deleteProductGroup(api: ApiClient, workspaceId: string, id: string) {
  return parseResponse(
    emptySchema,
    await api.delete(`/api/workspaces/${workspaceId}/product-groups/${id}`),
  );
}

export async function addProductGroupLinks(
  api: ApiClient,
  workspaceId: string,
  values: ProductGroupLinksAdd,
) {
  return parseResponse(
    emptySchema,
    await api.post(`/api/workspaces/${workspaceId}/product-groups/links`, values),
  );
}

export async function deleteProductGroupLinks(
  api: ApiClient,
  workspaceId: string,
  values: ProductGroupLinksDelete,
) {
  return parseResponse(
    emptySchema,
    await api.post(`/api/workspaces/${workspaceId}/product-groups/links/delete`, values),
  );
}
