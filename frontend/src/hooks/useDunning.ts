/**
 * Hooks des relances impayés (lot L5).
 *
 * La décision « faut-il relancer ? » est prise **par le serveur** : le client
 * ne fait qu'afficher la file et confirmer une action. C'est ce qui garantit
 * qu'un navigateur resté ouvert toute la nuit n'envoie pas une relance
 * obsolète.
 */
"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiClient } from "@/lib/api/client";

export const DUNNING_KEYS = {
  queue: "dunning-queue",
  settings: "dunning-settings",
  history: "dunning-history",
};

/** Facture échue proposée à la relance. */
export interface DunningCandidate {
  invoice_id: number;
  reference: string;
  partner_id: number;
  /** Nom du client (affiché dans la file). */
  partner_name: string | null;
  /** Téléphone et e-mail : pré-remplissent le dialogue d'envoi. */
  partner_phone: string | null;
  partner_email: string | null;
  due_date: string;
  days_overdue: number;
  bucket: string;
  amount_total: number;
  amount_due: number;
  /** Palier à envoyer maintenant (le plus haut atteint non encore notifié). */
  level: number;
  sent_level: number | null;
  last_sent_on: string | null;
}

/** Configuration effective des relances. */
export interface DunningSettings {
  enabled: boolean;
  levels: number[];
  channel: "queue" | "email" | "whatsapp_cloud" | string;
  template: string;
}

/** Relance déjà adressée. */
export interface DunningEvent {
  id: number;
  invoice_id: number;
  level: number;
  sent_on: string;
  channel: string;
  delivery_id: number | null;
  note: string | null;
  created_at: string;
}

export function useDunningQueue() {
  return useQuery({
    queryKey: [DUNNING_KEYS.queue],
    queryFn: async (): Promise<DunningCandidate[]> => {
      const res = await apiClient.get("/invoicing/dunning/queue");
      return res.data;
    },
    staleTime: 30_000,
  });
}

export function useDunningSettings() {
  return useQuery({
    queryKey: [DUNNING_KEYS.settings],
    queryFn: async (): Promise<DunningSettings> => {
      const res = await apiClient.get("/invoicing/dunning/settings");
      return res.data;
    },
    staleTime: 300_000,
  });
}

export function useInvoiceDunning(invoiceId: number | null) {
  return useQuery({
    queryKey: [DUNNING_KEYS.history, invoiceId],
    queryFn: async (): Promise<DunningEvent[]> => {
      const res = await apiClient.get(`/invoicing/invoices/${invoiceId}/dunning`);
      return res.data;
    },
    enabled: !!invoiceId,
  });
}

/** Marque une facture comme relancée (mode file d'actions). */
export function useMarkContacted() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      invoiceId,
      note,
    }: {
      invoiceId: number;
      note?: string;
    }): Promise<DunningEvent> => {
      const res = await apiClient.post(
        `/invoicing/dunning/${invoiceId}/mark-contacted`,
        { note: note ?? null },
      );
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [DUNNING_KEYS.queue] });
      queryClient.invalidateQueries({ queryKey: [DUNNING_KEYS.history] });
    },
  });
}
