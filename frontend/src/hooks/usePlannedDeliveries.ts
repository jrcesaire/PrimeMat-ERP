/**
 * Livraisons **prévues** du tableau de bord.
 *
 * Alimentées automatiquement par l'encaissement d'une facture (acompte ou
 * solde) : chaque bon planifié apparaît ici jusqu'à sa livraison.
 */
"use client";

import { useQuery } from "@tanstack/react-query";

import { apiClient } from "@/lib/api/client";

export interface PlannedDelivery {
  id: number;
  reference: string;
  /** Date attendue (ISO) — `null` si aucune date n'a pu être calculée. */
  expected_date: string | null;
  /** Jours restants ; négatif = en retard. */
  days_left: number | null;
  partner: string | null;
  address: string | null;
  invoice_reference: string | null;
  status: string;
  lines_count: number;
}

export const PLANNED_DELIVERIES_KEY = ["delivery-planned"];

export function usePlannedDeliveries(limit = 8) {
  return useQuery({
    queryKey: [...PLANNED_DELIVERIES_KEY, limit],
    queryFn: async (): Promise<PlannedDelivery[]> => {
      const res = await apiClient.get(`/delivery/notes/planned?limit=${limit}`);
      return res.data;
    },
    staleTime: 60 * 1000,
  });
}
