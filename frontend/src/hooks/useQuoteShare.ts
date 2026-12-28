/**
 * Partage en ligne d'un devis : lien public et accord du client.
 */
"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { HISTORY_KEY } from "@/hooks/useDocumentHistory";
import { apiClient } from "@/lib/api/client";

const SHARE_KEY = "quote-share";
const ACCEPTANCES_KEY = "online-acceptances";

export interface QuoteShare {
  /** Le lien s'ouvre encore. */
  active: boolean;
  path: string | null;
  /** Adresse publique de l'ERP réglée dans les paramètres, sinon `null`. */
  base_url: string | null;
  expires_at: string | null;
  viewed_at: string | null;
  accepted_at: string | null;
  accepted_name: string | null;
  /** Faux dès que le devis a changé après l'accord du client. */
  accepted_current: boolean;
  /** Motif qui a empêché la confirmation automatique. */
  blocked_reason: string | null;
  quote_status: string;
  partner_name: string | null;
  partner_phone: string | null;
  partner_email: string | null;
}

/** Suivi du lien ; relu régulièrement tant que le client peut valider. */
export function useQuoteShare(quoteId: number | null) {
  return useQuery({
    queryKey: [SHARE_KEY, quoteId],
    queryFn: async (): Promise<QuoteShare> =>
      (await apiClient.get(`/sales/quotes/${quoteId}/share`)).data,
    enabled: !!quoteId,
    staleTime: 15_000,
    refetchInterval: ({ state }) =>
      state.data?.active && state.data.quote_status === "draft" ? 30_000 : false,
  });
}

function useShareMutation(method: "post" | "delete") {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (quoteId: number): Promise<QuoteShare> =>
      (await apiClient[method](`/sales/quotes/${quoteId}/share`)).data,
    // Une lecture déjà partie rendrait l'état d'avant et arrêterait le suivi.
    onMutate: (quoteId) => queryClient.cancelQueries({ queryKey: [SHARE_KEY, quoteId] }),
    onSuccess: (share, quoteId) => {
      queryClient.setQueryData([SHARE_KEY, quoteId], share);
      void queryClient.invalidateQueries({ queryKey: [HISTORY_KEY, "quote", quoteId] });
    },
  });
}

/** Crée le lien, ou prolonge celui qui existe. */
export const useCreateQuoteShare = () => useShareMutation("post");

/** Désactive le lien déjà envoyé. */
export const useRevokeQuoteShare = () => useShareMutation("delete");

export interface OnlineAcceptance {
  quote_id: number;
  reference: string;
  accepted_name: string | null;
  accepted_at: string;
  state: "to_invoice" | "blocked";
  blocked_reason: string | null;
}

/** Devis validés en ligne qui attendent une facture ou une correction. */
export function useOnlineAcceptances(enabled: boolean) {
  return useQuery({
    queryKey: [ACCEPTANCES_KEY],
    queryFn: async (): Promise<OnlineAcceptance[]> =>
      (await apiClient.get("/sales/online-acceptances")).data,
    enabled,
    staleTime: 30_000,
    refetchInterval: 60_000,
  });
}
