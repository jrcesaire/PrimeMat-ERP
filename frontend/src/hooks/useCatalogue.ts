/**
 * Hooks pour le module Catalogue — produits, catégories, unités.
 */
"use client";

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { fetchAll } from "@/lib/api/fetch-all";
import {
  AttributeValue,
  CategoryTreeNode,
  Product,
  ProductAttribute,
  ProductCategory,
  ProductPayload,
  ProductPriceLine,
  ProductRelatedLine,
  ProductSupplierLine,
  ProductTaxLine,
  ProductUnit,
  ProductProperty,
  ProductVariant,
  TaxItem,
} from "@/lib/types";

export const CATALOGUE_KEYS = {
  products: "catalogue-products",
  categories: "catalogue-categories",
  units: "catalogue-units",
};

// --- Products ---
/** Produits ; sans `limit`, **tous** ceux qui correspondent aux filtres. */
export function useProducts(
  search?: string,
  limit: number | null = null,
  categoryId?: number | null,
) {
  return useQuery({
    queryKey: [CATALOGUE_KEYS.products, search ?? null, limit, categoryId ?? null],
    queryFn: async (): Promise<Product[]> => {
      const params = {
        search: search?.trim() || undefined,
        category_id: categoryId || undefined,
      };
      if (limit === null) return fetchAll<Product>("/catalogue/products", params);
      const res = await apiClient.get("/catalogue/products", {
        params: { ...params, limit },
      });
      return res.data;
    },
  });
}

/**
 * Liste paginée de produits (lot L1-bis) : total dans `X-Total-Count`, tri et
 * recherche délégués au serveur. `useProducts()` reste utilisée par les écrans
 * qui ont besoin de toute la liste (sélecteurs, POS, nomenclatures).
 */
export function useProductsPage({
  page = 1,
  pageSize = 20,
  search,
  archived = false,
  sort,
  order = "asc",
  enabled = true,
}: {
  page?: number;
  pageSize?: number;
  search?: string;
  archived?: boolean;
  sort?: string | null;
  order?: "asc" | "desc";
  enabled?: boolean;
} = {}) {
  return useQuery({
    queryKey: [
      CATALOGUE_KEYS.products,
      "page",
      page,
      pageSize,
      search ?? "",
      archived,
      sort ?? "",
      order,
    ],
    queryFn: async (): Promise<{ items: Product[]; total: number }> => {
      const params: Record<string, string | number | boolean> = {
        archived,
        skip: (page - 1) * pageSize,
        limit: pageSize,
      };
      if (search && search.trim().length >= 2) params.search = search.trim();
      if (sort) {
        params.sort = sort;
        params.order = order;
      }
      const res = await apiClient.get("/catalogue/products", { params });
      const items = res.data as Product[];
      const raw = Number(res.headers["x-total-count"]);
      return { items, total: Number.isFinite(raw) ? raw : items.length };
    },
    enabled,
  });
}

export function useProduct(productId: number) {
  return useQuery({
    queryKey: [CATALOGUE_KEYS.products, productId],
    queryFn: async (): Promise<Product> => {
      const res = await apiClient.get(`/catalogue/products/${productId}`);
      return res.data;
    },
    enabled: !!productId,
  });
}

/**
 * Image principale d'un produit, récupérée en blob avec le token JWT.
 *
 * Un `<img src>` ne transporte pas l'en-tête Authorization : on charge donc
 * l'image via axios (intercepteur d'authentification) puis on l'expose sous
 * forme d'URL objet dans le composant `ProductThumb`. La clé de stockage
 * change à chaque upload, ce qui sert aussi de cache-busting.
 */
export function useProductImageBlob(
  productId: number | null | undefined,
  imageKey?: string | null,
) {
  return useQuery({
    queryKey: ["product-image", productId, imageKey ?? null],
    queryFn: async (): Promise<Blob> => {
      const res = await apiClient.get(`/catalogue/products/${productId}/image`, {
        responseType: "blob",
      });
      return res.data as Blob;
    },
    enabled: !!productId && !!imageKey,
    staleTime: Infinity,
    gcTime: 30 * 60 * 1000,
    retry: false,
  });
}

// --- Categories ---
export function useCategories() {
  return useQuery({
    queryKey: [CATALOGUE_KEYS.categories],
    queryFn: async (): Promise<ProductCategory[]> => {
      const res = await apiClient.get("/catalogue/categories");
      return res.data;
    },
  });
}

/** Arborescence des catégories avec modes de vente résolus. */
export function useCategoryTree() {
  return useQuery({
    queryKey: ["catalogue-category-tree"],
    queryFn: async (): Promise<CategoryTreeNode[]> => {
      const res = await apiClient.get("/catalogue/categories/tree");
      return res.data;
    },
  });
}

export interface CategoryUsage {
  category_id: number;
  count: number;
}

/** Nombre de produits par catégorie (classement PoS « plus utilisées »). */
export function useCategoryUsage() {
  return useQuery({
    queryKey: ["catalogue-category-usage"],
    queryFn: async (): Promise<CategoryUsage[]> => {
      const res = await apiClient.get("/catalogue/categories/usage");
      return res.data;
    },
    staleTime: 60 * 1000,
  });
}

// --- Mutations ---
export function useCreateProduct() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (data: ProductPayload): Promise<Product> => {
      const res = await apiClient.post("/catalogue/products", data);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [CATALOGUE_KEYS.products] });
    },
  });
}

export function useUpdateProduct() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      id,
      data,
    }: {
      id: number;
      data: ProductPayload;
    }): Promise<Product> => {
      const res = await apiClient.put(`/catalogue/products/${id}`, data);
      return res.data;
    },
    onSuccess: (_d, vars) => {
      queryClient.invalidateQueries({ queryKey: [CATALOGUE_KEYS.products] });
      queryClient.invalidateQueries({ queryKey: [CATALOGUE_KEYS.products, vars.id] });
      for (const key of [
        "product-taxes",
        "product-related",
        "product-price-lines",
        "product-suppliers",
      ]) {
        queryClient.invalidateQueries({ queryKey: [key, vars.id] });
      }
    },
  });
}

/** Supprime un produit (204). Le serveur refuse si des documents y sont liés. */
export function useDeleteProduct() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: number): Promise<void> => {
      await apiClient.delete(`/catalogue/products/${id}`);
    },
    onSuccess: (_d, id) => {
      queryClient.invalidateQueries({ queryKey: [CATALOGUE_KEYS.products] });
      queryClient.removeQueries({ queryKey: [CATALOGUE_KEYS.products, id] });
    },
  });
}

/**
 * « Rétablir la version groupe » (D-06).
 *
 * Supprime la surcharge locale d'un article : le produit redevient celui du
 * socle, partagé par tous les établissements.
 */
export function useRestoreProductOverride() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: number): Promise<void> => {
      await apiClient.delete(`/catalogue/products/${id}/override`);
    },
    onSuccess: (_d, id) => {
      queryClient.invalidateQueries({ queryKey: [CATALOGUE_KEYS.products] });
      queryClient.removeQueries({ queryKey: [CATALOGUE_KEYS.products, id] });
    },
  });
}

/** Téléverse l'image principale du produit (JPEG/PNG/WebP, ≤ 5 Mo). */
export function useUploadProductImage() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      productId,
      file,
    }: {
      productId: number;
      file: File;
    }): Promise<Product> => {
      const form = new FormData();
      form.append("file", file);
      const res = await apiClient.post(
        `/catalogue/products/${productId}/image`,
        form,
        { headers: { "Content-Type": "multipart/form-data" } },
      );
      return res.data;
    },
    onSuccess: (_d, vars) => {
      queryClient.invalidateQueries({ queryKey: [CATALOGUE_KEYS.products] });
      queryClient.invalidateQueries({ queryKey: [CATALOGUE_KEYS.products, vars.productId] });
      queryClient.invalidateQueries({ queryKey: ["product-image", vars.productId] });
    },
  });
}

/** Supprime l'image principale du produit. */
export function useDeleteProductImage() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (productId: number): Promise<void> => {
      await apiClient.delete(`/catalogue/products/${productId}/image`);
    },
    onSuccess: (_d, productId) => {
      queryClient.invalidateQueries({ queryKey: [CATALOGUE_KEYS.products] });
      queryClient.invalidateQueries({ queryKey: [CATALOGUE_KEYS.products, productId] });
      queryClient.invalidateQueries({ queryKey: ["product-image", productId] });
    },
  });
}

export function useCreateCategory() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (data: {
      name: string;
      code?: string | null;
      description?: string | null;
      parent_id?: number | null;
      sale_mode?: string;
    }): Promise<ProductCategory> => {
      const res = await apiClient.post("/catalogue/categories", data);
      queryClient.invalidateQueries({ queryKey: [CATALOGUE_KEYS.categories] });
      queryClient.invalidateQueries({ queryKey: ["catalogue-category-tree"] });
      return res.data;
    },
  });
}

/** Modifie une catégorie existante. */
export function useUpdateCategory() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      id,
      data,
    }: {
      id: number;
      data: {
        name?: string;
        code?: string | null;
        description?: string | null;
        parent_id?: number | null;
        sale_mode?: string;
      };
    }): Promise<ProductCategory> => {
      const res = await apiClient.put(`/catalogue/categories/${id}`, data);
      queryClient.invalidateQueries({ queryKey: [CATALOGUE_KEYS.categories] });
      queryClient.invalidateQueries({ queryKey: ["catalogue-category-tree"] });
      return res.data;
    },
  });
}

/** Supprime une catégorie (204 attendu). */
export function useDeleteCategory() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: number): Promise<void> => {
      await apiClient.delete(`/catalogue/categories/${id}`);
      queryClient.invalidateQueries({ queryKey: [CATALOGUE_KEYS.categories] });
      queryClient.invalidateQueries({ queryKey: ["catalogue-category-tree"] });
    },
  });
}

// --- Units ---
export function useUnits() {
  return useQuery({
    queryKey: [CATALOGUE_KEYS.units],
    queryFn: async (): Promise<ProductUnit[]> => {
      const res = await apiClient.get("/catalogue/units");
      return res.data;
    },
  });
}

/** Crée une unité de mesure (code unique par entreprise). */
export function useCreateUnit() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (data: {
      name: string;
      code: string;
      symbol?: string | null;
    }): Promise<ProductUnit> => {
      const res = await apiClient.post("/catalogue/units", data);
      return res.data;
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: [CATALOGUE_KEYS.units] }),
  });
}

/** Modifie une unité existante. */
export function useUpdateUnit() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({
      id,
      data,
    }: {
      id: number;
      data: { name?: string; code?: string; symbol?: string | null; is_active?: boolean };
    }): Promise<ProductUnit> => {
      const res = await apiClient.put(`/catalogue/units/${id}`, data);
      return res.data;
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: [CATALOGUE_KEYS.units] }),
  });
}

/** Supprime une unité non utilisée (sinon le serveur répond 409). */
export function useDeleteUnit() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (id: number): Promise<void> => {
      await apiClient.delete(`/catalogue/units/${id}`);
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: [CATALOGUE_KEYS.units] }),
  });
}
// --- Propriétés & variantes ---
export function useProperties() {
  return useQuery({
    queryKey: ["catalogue-properties"],
    queryFn: async (): Promise<ProductProperty[]> => {
      const res = await apiClient.get("/catalogue/properties");
      return res.data;
    },
  });
}

/** Renomme / réordonne / désactive une propriété de la bibliothèque. */
export function useUpdateProperty() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({
      id,
      data,
    }: {
      id: number;
      data: { name?: string; position?: number; is_active?: boolean };
    }): Promise<ProductProperty> => {
      const res = await apiClient.put(`/catalogue/properties/${id}`, data);
      return res.data;
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["catalogue-properties"] });
      qc.invalidateQueries({ queryKey: ["product-attributes"] });
      qc.invalidateQueries({ queryKey: [CATALOGUE_KEYS.products] });
    },
  });
}

export function useVariants(productId: number) {
  return useQuery({
    queryKey: ["product-variants", productId],
    queryFn: async (): Promise<ProductVariant[]> => {
      const res = await apiClient.get(`/catalogue/products/${productId}/variants`);
      return res.data;
    },
    enabled: !!productId,
  });
}

/**
 * Attributs déclarés du produit, avec les écarts de prix par valeur.
 * Liste vide = produit sans attribut : le devis n'affiche aucune case.
 */
export function useProductAttributes(productId: number | null) {
  return useQuery({
    queryKey: ["product-attributes", productId],
    queryFn: async (): Promise<ProductAttribute[]> => {
      const res = await apiClient.get(`/catalogue/products/${productId}/attributes`);
      return res.data;
    },
    enabled: !!productId,
  });
}

/** Déclare les axes de variation autorisés sur un produit (remplace). */
export function useSetProductAttributes() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({
      productId,
      propertyIds,
    }: {
      productId: number;
      propertyIds: number[];
    }): Promise<ProductAttribute[]> => {
      const res = await apiClient.put(`/catalogue/products/${productId}/attributes`, {
        property_ids: propertyIds,
      });
      return res.data;
    },
    onSuccess: (_d, vars) => {
      qc.invalidateQueries({ queryKey: ["product-attributes", vars.productId] });
      qc.invalidateQueries({ queryKey: [CATALOGUE_KEYS.products] });
    },
  });
}

/** Règle l'écart de prix d'une valeur d'attribut. */
export function useUpdatePropertyValue() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({
      valueId,
      data,
    }: {
      valueId: number;
      data: Partial<Pick<AttributeValue, "value" | "price_delta" | "price_per_meter_delta">>;
    }): Promise<AttributeValue> => {
      const res = await apiClient.patch(`/catalogue/properties/values/${valueId}`, data);
      return res.data;
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["catalogue-properties"] });
      qc.invalidateQueries({ queryKey: ["product-attributes"] });
    },
  });
}

function invalidateVariants(qc: ReturnType<typeof useQueryClient>) {
  qc.invalidateQueries({ queryKey: ["product-variants"] });
  qc.invalidateQueries({ queryKey: [CATALOGUE_KEYS.products] });
}

export function useCreateProperty() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (data: { name: string; values?: string[] }): Promise<ProductProperty> => {
      const res = await apiClient.post("/catalogue/properties", data);
      return res.data;
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["catalogue-properties"] }),
  });
}

export function useDeleteProperty() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (propertyId: number) => {
      await apiClient.delete(`/catalogue/properties/${propertyId}`);
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["catalogue-properties"] }),
  });
}

export function useAddPropertyValue() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ propertyId, value }: { propertyId: number; value: string }): Promise<unknown> => {
      const res = await apiClient.post(`/catalogue/properties/${propertyId}/values`, { value });
      return res.data;
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["catalogue-properties"] }),
  });
}

export function useDeletePropertyValue() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ propertyId, valueId }: { propertyId: number; valueId: number }) => {
      await apiClient.delete(`/catalogue/properties/${propertyId}/values/${valueId}`);
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["catalogue-properties"] }),
  });
}

export function useGenerateVariants() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ productId, values, copyPrices = true }: {
      productId: number;
      values: Record<number, number[]>;
      copyPrices?: boolean;
    }): Promise<ProductVariant[]> => {
      const res = await apiClient.post(`/catalogue/products/${productId}/variants/generate`, {
        values,
        copy_prices: copyPrices,
      });
      return res.data;
    },
    onSuccess: (_d, vars) => invalidateVariants(qc),
  });
}

export function useUpdateVariant() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, data }: { id: number; data: Partial<ProductVariant> }): Promise<ProductVariant> => {
      const res = await apiClient.patch(`/catalogue/variants/${id}`, data);
      return res.data;
    },
    onSuccess: (_d, vars) => invalidateVariants(qc),
  });
}

export function useDeleteVariant() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (id: number) => {
      await apiClient.delete(`/catalogue/variants/${id}`);
    },
    onSuccess: (_d, id) => invalidateVariants(qc),
  });
}

// ---------------------------------------------------------------------------
// Onglets du formulaire produit
// ---------------------------------------------------------------------------
function useProductCollection<T>(
  key: string,
  path: string,
  productId: number | null,
) {
  return useQuery({
    queryKey: [key, productId],
    queryFn: async (): Promise<T[]> => {
      const res = await apiClient.get(`/catalogue/products/${productId}/${path}`);
      return res.data;
    },
    enabled: !!productId,
  });
}

/** Taxes configurées (référentiel comptable). */
export function useTaxes() {
  return useQuery({
    queryKey: ["taxes"],
    queryFn: async (): Promise<TaxItem[]> => {
      const res = await apiClient.get("/core/system/taxes");
      return res.data;
    },
    staleTime: 5 * 60 * 1000,
  });
}

/** Taxes de vente / achat déclarées sur un produit. */
export function useProductTaxes(productId: number | null) {
  return useProductCollection<ProductTaxLine>("product-taxes", "taxes", productId);
}

/** Produits liés (optionnels, accessoires, alternatives). */
export function useProductRelated(productId: number | null) {
  return useProductCollection<ProductRelatedLine>(
    "product-related",
    "related",
    productId,
  );
}

/** Lignes de liste de prix du produit. */
export function useProductPriceLines(productId: number | null) {
  return useProductCollection<ProductPriceLine>(
    "product-price-lines",
    "price-lines",
    productId,
  );
}

/** Fournisseurs du produit. */
export function useProductSuppliers(productId: number | null) {
  return useProductCollection<ProductSupplierLine>(
    "product-suppliers",
    "suppliers",
    productId,
  );
}


/** Archive un produit, ou le remet dans les listes de choix. */
export function useArchiveProduct() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, archived }: { id: number; archived: boolean }): Promise<void> => {
      await apiClient.post(`/catalogue/products/${id}/${archived ? "archive" : "unarchive"}`);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [CATALOGUE_KEYS.products] });
    },
  });
}
