/**
 * Hooks du domaine « catalogue par établissement ».
 *
 * Les mutations invalident la page, le résumé (compteurs) et la liste des
 * établissements : sans cela, la console afficherait un compteur périmé après
 * une bascule, ce qui est pire que pas de compteur du tout.
 */
"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiClient } from "@/lib/api/client";
import type {
  AvailabilityPage,
  AvailabilityResult,
  AvailabilitySummary,
} from "@/lib/types";

import { AGENCY_ADMIN_KEYS } from "./useAgenciesAdmin";

export const AVAILABILITY_KEYS = {
  page: "admin-availability",
  summary: "admin-availability-summary",
  categories: "admin-availability-categories",
};

export interface AvailabilityFilters {
  q: string;
  status: "" | "enabled" | "disabled";
  page: number;
  pageSize?: number;
}

export function useAvailabilityPage(
  agencyId: number | null,
  filters: AvailabilityFilters,
) {
  const pageSize = filters.pageSize ?? 50;
  return useQuery({
    queryKey: [AVAILABILITY_KEYS.page, agencyId, filters.q, filters.status, filters.page],
    queryFn: async (): Promise<AvailabilityPage> => {
      const response = await apiClient.get(
        `/catalogue/agencies/${agencyId}/products`,
        {
          params: {
            q: filters.q || undefined,
            status: filters.status || undefined,
            skip: filters.page * pageSize,
            limit: pageSize,
          },
        },
      );
      return response.data;
    },
    enabled: agencyId !== null,
    staleTime: 1000 * 15,
  });
}

export function useAvailabilitySummary() {
  return useQuery({
    queryKey: [AVAILABILITY_KEYS.summary],
    queryFn: async (): Promise<AvailabilitySummary> => {
      const response = await apiClient.get("/catalogue/agencies/availability");
      return response.data;
    },
    staleTime: 1000 * 30,
  });
}

/** Catégories du socle (pour l'action de masse). */
export function useProductCategories() {
  return useQuery({
    queryKey: [AVAILABILITY_KEYS.categories],
    queryFn: async (): Promise<{ id: number; name: string }[]> => {
      const response = await apiClient.get("/catalogue/categories");
      return response.data;
    },
    staleTime: 1000 * 60 * 5,
  });
}

function useInvalidate(agencyId?: number) {
  const queryClient = useQueryClient();
  return () => {
    void queryClient.invalidateQueries({ queryKey: [AVAILABILITY_KEYS.page] });
    void queryClient.invalidateQueries({ queryKey: [AVAILABILITY_KEYS.summary] });
    void queryClient.invalidateQueries({ queryKey: [AGENCY_ADMIN_KEYS.list] });
    if (agencyId !== undefined) {
      void queryClient.invalidateQueries({
        queryKey: [AGENCY_ADMIN_KEYS.detail, agencyId],
      });
    }
  };
}

export function useSetAvailability(agencyId: number) {
  const invalidate = useInvalidate(agencyId);
  return useMutation({
    mutationFn: async (payload: {
      productId: number;
      isActive: boolean;
    }): Promise<AvailabilityResult> => {
      const response = await apiClient.put(
        `/catalogue/agencies/${agencyId}/products`,
        { items: [{ product_id: payload.productId, is_active: payload.isActive }] },
      );
      return response.data;
    },
    onSuccess: invalidate,
  });
}

export function useBulkAvailability(agencyId: number) {
  const invalidate = useInvalidate(agencyId);
  return useMutation({
    mutationFn: async (payload: {
      isActive: boolean;
      categoryId?: number | null;
      productIds?: number[];
    }): Promise<AvailabilityResult> => {
      const response = await apiClient.post(
        `/catalogue/agencies/${agencyId}/products/bulk`,
        {
          is_active: payload.isActive,
          category_id: payload.categoryId ?? null,
          product_ids: payload.productIds ?? [],
        },
      );
      return response.data;
    },
    onSuccess: invalidate,
  });
}
