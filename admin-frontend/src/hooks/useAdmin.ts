/**
 * Hooks de données de la console.
 *
 * Une seule règle : **rien n'est calculé côté client**. Les agrégats viennent
 * de `/core/admin/overview` ; le navigateur n'additionne jamais deux listes.
 */
"use client";

import { useQuery } from "@tanstack/react-query";

import { apiClient } from "@/lib/api/client";
import { buildAuditParams, type AuditFilters } from "@/lib/audit";
import type {
  AdminActivityItem,
  AdminAuditAction,
  AdminAuditPage,
  AdminOverview,
} from "@/lib/types";

import { QUERY_KEYS } from "./useAuth";

export function useOverview() {
  return useQuery({
    queryKey: [QUERY_KEYS.overview],
    queryFn: async (): Promise<AdminOverview> => {
      const response = await apiClient.get("/core/admin/overview");
      return response.data;
    },
    // Un écran d'administration n'a pas besoin d'être « temps réel » : on
    // rafraîchit à l'ouverture de la page et au retour sur l'onglet, sans
    // interroger le serveur en boucle.
    staleTime: 1000 * 60,
    refetchOnWindowFocus: true,
  });
}

export function useActivity(limit = 15) {
  return useQuery({
    queryKey: [QUERY_KEYS.activity, limit],
    queryFn: async (): Promise<AdminActivityItem[]> => {
      const response = await apiClient.get("/core/admin/activity", {
        params: { limit },
      });
      return response.data;
    },
    staleTime: 1000 * 60,
  });
}

/** Journal filtrable et paginé (phase 7). */
export function useAudit(filters: AuditFilters) {
  const params = buildAuditParams(filters);
  return useQuery({
    queryKey: [QUERY_KEYS.audit, params],
    queryFn: async (): Promise<AdminAuditPage> => {
      const response = await apiClient.get("/core/admin/audit", { params });
      return response.data;
    },
    // Le journal bouge à chaque action d'administration : on le rafraîchit à
    // l'ouverture et au retour sur l'onglet, sans interroger en boucle.
    staleTime: 1000 * 20,
    refetchOnWindowFocus: true,
  });
}

/** Actions réellement présentes — alimente le filtre, jamais une liste figée. */
export function useAuditActions() {
  return useQuery({
    queryKey: [QUERY_KEYS.auditActions],
    queryFn: async (): Promise<AdminAuditAction[]> => {
      const response = await apiClient.get("/core/admin/audit/actions");
      return response.data;
    },
    staleTime: 1000 * 60 * 5,
  });
}
