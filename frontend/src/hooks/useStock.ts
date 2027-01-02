/**
 * Hooks pour le module Stock — entrepôts, niveaux, mouvements.
 */
"use client";

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { fetchAll } from "@/lib/api/fetch-all";
import {
  MovementCreate,
  Warehouse,
  WarehouseCreate,
  StockLevel,
  StockMovement,
} from "@/lib/types";

export const STOCK_KEYS = {
  warehouses: "stock-warehouses",
  levels: "stock-levels",
  movements: "stock-movements",
};

export function useWarehouses() {
  return useQuery({
    queryKey: [STOCK_KEYS.warehouses],
    queryFn: async (): Promise<Warehouse[]> => {
      const res = await apiClient.get("/stock/warehouses");
      return res.data;
    },
  });
}

export function useStockLevels(productId?: number, warehouseId?: number) {
  return useQuery({
    queryKey: [STOCK_KEYS.levels, productId, warehouseId],
    queryFn: () =>
      fetchAll<StockLevel>("/stock/levels", {
        product_id: productId || undefined,
        warehouse_id: warehouseId || undefined,
      }),
  });
}

/**
 * Niveaux de stock paginés (lot L1) : libellés produit/entrepôt fournis par le
 * serveur, tri et recherche délégués à l'API.
 */
export function useStockLevelsPage({
  page = 1,
  pageSize = 20,
  q,
  sort,
  order = "asc",
  enabled = true,
}: {
  page?: number;
  pageSize?: number;
  q?: string;
  sort?: string | null;
  order?: "asc" | "desc";
  enabled?: boolean;
} = {}) {
  return useQuery({
    queryKey: [STOCK_KEYS.levels, "page", page, pageSize, q ?? "", sort ?? "", order],
    queryFn: async (): Promise<{ items: StockLevel[]; total: number }> => {
      const params: Record<string, string | number> = {
        skip: (page - 1) * pageSize,
        limit: pageSize,
      };
      if (q && q.trim().length >= 2) params.q = q.trim();
      if (sort) {
        params.sort = sort;
        params.order = order;
      }
      const res = await apiClient.get("/stock/levels", { params });
      const items = res.data as StockLevel[];
      const raw = Number(res.headers["x-total-count"]);
      return { items, total: Number.isFinite(raw) ? raw : items.length };
    },
    enabled,
  });
}

export function useStockMovements(skip = 0, limit = 50, productId?: number) {
  return useQuery({
    queryKey: [STOCK_KEYS.movements, skip, limit, productId],
    queryFn: async (): Promise<StockMovement[]> => {
      const params = new URLSearchParams({
        skip: String(skip),
        limit: String(limit),
      });
      if (productId) params.append("product_id", String(productId));
      const res = await apiClient.get(`/stock/movements?${params.toString()}`);
      return res.data;
    },
  });
}

export function useCreateWarehouse() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (data: WarehouseCreate): Promise<Warehouse> => {
      const res = await apiClient.post("/stock/warehouses", data);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [STOCK_KEYS.warehouses] });
    },
  });
}

export function useUpdateWarehouse() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      id,
      ...data
    }: { id: number } & Pick<WarehouseCreate, "name" | "agency_id">): Promise<Warehouse> => {
      const res = await apiClient.patch(`/stock/warehouses/${id}`, data);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [STOCK_KEYS.warehouses] });
      queryClient.invalidateQueries({ queryKey: [STOCK_KEYS.levels] });
    },
  });
}

export function useCreateMovement() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (data: MovementCreate): Promise<StockMovement> => {
      const res = await apiClient.post("/stock/movements", data);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [STOCK_KEYS.movements] });
      queryClient.invalidateQueries({ queryKey: [STOCK_KEYS.levels] });
    },
  });
}
