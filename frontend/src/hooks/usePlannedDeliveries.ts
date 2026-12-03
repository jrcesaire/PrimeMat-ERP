/**
 * Livraisons **prévues** du tableau de bord.
 *
 * Alimentées automatiquement par le **premier** encaissement d'une facture
 * (acompte) : chaque bon planifié apparaît ici jusqu'à sa livraison.
 *
 * La date prévue est **modifiable** — et peut être volontairement laissée
 * « à préciser » (`expected_date: null`, `date_to_confirm: true`) : le client a
 * payé mais n'est pas encore prêt à réceptionner, ou la marchandise n'est pas
 * disponible. Un encaissement ultérieur (solde) ne déplace jamais l'échéance.
 */
"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiClient } from "@/lib/api/client";

export interface PlannedDelivery {
  id: number;
  reference: string;
  /** Date attendue (ISO) — `null` quand elle est « à préciser ». */
  expected_date: string | null;
  /** Jours restants ; négatif = en retard, `null` = date à préciser. */
  days_left: number | null;
  /** Vrai quand la date est volontairement laissée « à préciser ». */
  date_to_confirm: boolean;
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

/**
 * Fixe la date prévue d'une livraison planifiée.
 *
 * `expectedDate: null` la bascule en « à préciser ». Le bon reste au programme
 * (il n'est simplement jamais compté en retard).
 */
export function useUpdateDeliverySchedule() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      deliveryId,
      expectedDate,
    }: {
      deliveryId: number;
      expectedDate: string | null;
    }) => {
      const res = await apiClient.patch(
        `/delivery/notes/${deliveryId}/schedule`,
        { expected_date: expectedDate },
      );
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: PLANNED_DELIVERIES_KEY });
      queryClient.invalidateQueries({ queryKey: ["deliveries"] });
    },
  });
}

