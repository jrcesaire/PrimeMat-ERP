/**
 * Historique d'un devis ou d'une facture, et ajout de notes internes.
 */
"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiClient } from "@/lib/api/client";
import { historyPath, type DocumentHistory, type HistoryKind } from "@/lib/document-history";

export const HISTORY_KEY = "document-history";

/**
 * ``version`` change dès que le document est relu après une action : le volet
 * se met alors à jour sans que chaque bouton ait à le prévenir.
 */
export function useDocumentHistory(
  kind: HistoryKind,
  id: number,
  limit: number,
  version: number,
) {
  return useQuery({
    queryKey: [HISTORY_KEY, kind, id, limit, version],
    queryFn: async (): Promise<DocumentHistory> =>
      (await apiClient.get(historyPath(kind, id), { params: { limit } })).data,
    placeholderData: keepPreviousData,
    staleTime: 15_000,
  });
}

export function useAddHistoryNote(kind: HistoryKind, id: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (text: string) =>
      (await apiClient.post(`${historyPath(kind, id)}/notes`, { text })).data,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: [HISTORY_KEY, kind, id] }),
  });
}
