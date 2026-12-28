/** Товар со статистикой покупок (`ProductOut`). */
export interface Product {
  id: string;
  name: string;
  purchase_count: number;
  last_purchase_date: string | null;
  last_amount: string | null;
  last_quantity: string | null;
  last_unit: string | null;
  last_currency_code: string | null;
  group_count: number;
}

/** Краткая ссылка на группу (`ProductGroupRefOut`). */
export interface ProductGroupRef {
  id: string;
  name: string;
}

/** Товар и группы, в которые он входит (`ProductDetailOut`). */
export interface ProductDetail extends Product {
  groups: ProductGroupRef[];
}

/** Группа с числом прямых детей и родителей (`ProductGroupOut`). */
export interface ProductGroup {
  id: string;
  name: string;
  product_count: number;
  group_count: number;
  parent_count: number;
}

/** Группа, прямые подгруппы, товары и родители (`ProductGroupDetailOut`). */
export interface ProductGroupDetail extends ProductGroup {
  parents: ProductGroupRef[];
  groups: ProductGroup[];
  products: Product[];
}

/** Тело `POST /product-groups`. */
export interface ProductGroupCreate {
  name: string;
  parent_ids?: string[];
}

/** Тело `PATCH /product-groups/{id}`. */
export interface ProductGroupRename {
  name: string;
}

/** Тело `POST /product-groups/links`. Ответ пустой (204). */
export interface ProductGroupLinksAdd {
  parent_ids: string[];
  product_ids: string[];
  group_ids: string[];
}

/** Тело `POST /product-groups/links/delete`. */
export interface ProductGroupLinksDelete {
  parent_id: string;
  product_ids: string[];
  group_ids: string[];
}

/** Ответ `GET /product-groups/{id}/forbidden-parents`: сама группа и потомки. */
export interface ForbiddenParents {
  ids: string[];
}
