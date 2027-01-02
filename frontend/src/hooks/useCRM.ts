/**
 * Hooks pour le module CRM — partenaires, contacts, sites.
 */
"use client";

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { fetchAll } from "@/lib/api/fetch-all";
import type { PartnerAccountKind } from "@/lib/auxiliary-account";
import { Partner, Site, PartnerCreate } from "@/lib/types";

export const CRM_KEYS = {
  partners: "crm-partners",
  sites: "crm-sites",
};

export function usePartners(role?: string) {
  return useQuery({
    queryKey: [CRM_KEYS.partners, role],
    queryFn: () => fetchAll<Partner>("/crm/partners", { role }),
  });
}

/**
 * Liste paginée de partenaires (lot L1-bis).
 *
 * `usePartners()` reste utilisée par les écrans qui veulent toute la liste
 * (sélecteurs, tableaux de bord) ; cette version sert au tableau : total dans
 * `X-Total-Count`, tri et recherche délégués au serveur.
 */
export function usePartnersPage({
  page = 1,
  pageSize = 20,
  role,
  search,
  archived = false,
  sort,
  order = "asc",
  enabled = true,
}: {
  page?: number;
  pageSize?: number;
  role?: string;
  search?: string;
  archived?: boolean;
  sort?: string | null;
  order?: "asc" | "desc";
  /** Ne lance la requête qu'en mode tableau. */
  enabled?: boolean;
} = {}) {
  return useQuery({
    queryKey: [
      CRM_KEYS.partners,
      "page",
      page,
      pageSize,
      role ?? "",
      search ?? "",
      archived,
      sort ?? "",
      order,
    ],
    queryFn: async (): Promise<{ items: Partner[]; total: number }> => {
      const params: Record<string, string | number | boolean> = {
        archived,
        skip: (page - 1) * pageSize,
        limit: pageSize,
      };
      if (role) params.role = role;
      if (search && search.trim().length >= 2) params.search = search.trim();
      if (sort) {
        params.sort = sort;
        params.order = order;
      }
      const res = await apiClient.get("/crm/partners", { params });
      const items = res.data as Partner[];
      const raw = Number(res.headers["x-total-count"]);
      return { items, total: Number.isFinite(raw) ? raw : items.length };
    },
    enabled,
  });
}

export function usePartner(partnerId: number) {
  return useQuery({
    queryKey: [CRM_KEYS.partners, partnerId],
    queryFn: async (): Promise<Partner> => {
      const res = await apiClient.get(`/crm/partners/${partnerId}`);
      return res.data;
    },
    enabled: !!partnerId,
  });
}

/** Comptes collectifs possibles et prochain numéro auxiliaire libre. */
export interface AuxiliaryAccountSuggestion {
  kind: PartnerAccountKind;
  roots: { code: string; label: string }[];
  root: string;
  /** Nombre de chiffres du compte, réglé dans les paramètres comptables. */
  length: number;
  /** `null` : tous les numéros de ce compte collectif sont attribués. */
  number: number | null;
  account: string | null;
}

export function useAuxiliaryAccountSuggestion(
  kind: PartnerAccountKind,
  root?: string,
) {
  return useQuery({
    // Sous la clé des tiers : créer ou modifier une fiche rafraîchit le numéro.
    queryKey: [CRM_KEYS.partners, "auxiliary-account", kind, root ?? ""],
    queryFn: async (): Promise<AuxiliaryAccountSuggestion> => {
      const res = await apiClient.get("/crm/partners/auxiliary-account", {
        params: { kind, root },
      });
      return res.data;
    },
  });
}

export function useClients() {
  return usePartners("client");
}

export function useSuppliers() {
  return usePartners("supplier");
}

export function useSites() {
  return useQuery({
    queryKey: [CRM_KEYS.sites],
    queryFn: async (): Promise<Site[]> => {
      const res = await apiClient.get("/crm/sites");
      return res.data;
    },
  });
}

export function useCreatePartner() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (data: PartnerCreate): Promise<Partner> => {
      const res = await apiClient.post("/crm/partners", data);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [CRM_KEYS.partners] });
      queryClient.invalidateQueries({ queryKey: ["purchases-suppliers"] });
    },
  });
}

export function useUpdatePartner() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      id,
      data,
    }: {
      id: number;
      data: Partial<PartnerCreate>;
    }): Promise<Partner> => {
      const res = await apiClient.put(`/crm/partners/${id}`, data);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [CRM_KEYS.partners] });
      queryClient.invalidateQueries({ queryKey: ["purchases-suppliers"] });
    },
  });
}

/**
 * « Rétablir la version groupe » (D-06).
 *
 * Supprime la surcharge locale d'un tiers : la fiche redevient celle du socle,
 * partagée par tous les établissements.
 */
export function useRestorePartnerOverride() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: number): Promise<void> => {
      await apiClient.delete(`/crm/partners/${id}/override`);
    },
    onSuccess: (_d, id) => {
      queryClient.invalidateQueries({ queryKey: [CRM_KEYS.partners] });
      queryClient.invalidateQueries({ queryKey: ["purchases-suppliers"] });
      queryClient.removeQueries({ queryKey: [CRM_KEYS.partners, id] });
    },
  });
}

/**
 * Supprime un contact (204).
 *
 * Le serveur peut refuser (409) lorsqu'un document est rattaché au partenaire,
 * ou lorsque la fiche appartient au socle partagé (il faut alors la
 * personnaliser puis retirer la personnalisation) : l'appelant affiche le
 * message renvoyé par l'API.
 */
export function useDeletePartner() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: number): Promise<void> => {
      await apiClient.delete(`/crm/partners/${id}`);
    },
    onSuccess: (_d, id) => {
      queryClient.invalidateQueries({ queryKey: [CRM_KEYS.partners] });
      queryClient.invalidateQueries({ queryKey: ["purchases-suppliers"] });
      queryClient.removeQueries({ queryKey: [CRM_KEYS.partners, id] });
    },
  });
}

/** Archive un tiers, ou le remet dans les listes de choix. */
export function useArchivePartner() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, archived }: { id: number; archived: boolean }): Promise<void> => {
      await apiClient.post(`/crm/partners/${id}/${archived ? "archive" : "unarchive"}`);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [CRM_KEYS.partners] });
      queryClient.invalidateQueries({ queryKey: ["purchases-suppliers"] });
    },
  });
}
