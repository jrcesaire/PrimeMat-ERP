/**
 * Hooks de l'assistant IA — demande client → brouillon de devis.
 */
"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { SALES_KEYS } from "@/hooks/useSales";
import { apiClient } from "@/lib/api/client";
import type { AiQuoteRequest, AiQuoteRequestItem, AiStatus } from "@/lib/ai-quotes";

const KEY = "ai-quote-requests";
/** La lecture d'un document peut dépasser le délai par défaut (30 s). */
const AI_TIMEOUT = 280_000;

export function useAiStatus() {
  return useQuery({
    queryKey: ["ai-status"],
    queryFn: async (): Promise<AiStatus> => (await apiClient.get("/ai/status")).data,
  });
}

export function useAiQuoteRequests() {
  return useQuery({
    queryKey: [KEY],
    queryFn: async (): Promise<AiQuoteRequestItem[]> =>
      (await apiClient.get("/ai/quote-requests")).data,
  });
}

export function useAiQuoteRequest(id: number | null) {
  return useQuery({
    queryKey: [KEY, id],
    queryFn: async (): Promise<AiQuoteRequest> =>
      (await apiClient.get(`/ai/quote-requests/${id}`)).data,
    enabled: id !== null,
    // Le devis a pu être modifié dans l'éditeur entre-temps.
    refetchOnMount: "always",
  });
}

export function useAnalyzeRequest() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (input: {
      text: string;
      file: File | null;
      partnerId: number | null;
    }): Promise<AiQuoteRequest> => {
      const form = new FormData();
      form.append("text", input.text);
      if (input.file) form.append("file", input.file);
      if (input.partnerId) form.append("partner_id", String(input.partnerId));
      return (await apiClient.post("/ai/quote-requests", form, { timeout: AI_TIMEOUT })).data;
    },
    onSuccess: (data) => {
      queryClient.setQueryData([KEY, data.id], data);
      queryClient.invalidateQueries({ queryKey: [KEY], exact: true });
      queryClient.invalidateQueries({ queryKey: [SALES_KEYS.quotes] });
    },
  });
}

export type AiQuoteAction =
  | { type: "message"; message: string }
  | { type: "partner"; partnerId: number }
  | {
      type: "line";
      lineId: number;
      data: {
        product_id?: number;
        quantity?: number;
        cuts?: { quantity: number; length: number }[];
        confirm?: boolean;
      };
    }
  | { type: "remove"; lineId: number }
  | { type: "undo" };

/** Toute action renvoie la demande complète : l'écran affiche l'état du serveur. */
export function useAiQuoteAction(id: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (action: AiQuoteAction): Promise<AiQuoteRequest> => {
      const root = `/ai/quote-requests/${id}`;
      switch (action.type) {
        case "message":
          return (
            await apiClient.post(
              `${root}/messages`,
              { message: action.message },
              { timeout: AI_TIMEOUT },
            )
          ).data;
        case "partner":
          return (await apiClient.put(`${root}/partner`, { partner_id: action.partnerId })).data;
        case "line":
          return (await apiClient.patch(`${root}/lines/${action.lineId}`, action.data)).data;
        case "remove":
          return (await apiClient.delete(`${root}/lines/${action.lineId}`)).data;
        case "undo":
          return (await apiClient.post(`${root}/undo`)).data;
      }
    },
    onSuccess: (data) => {
      queryClient.setQueryData([KEY, id], data);
      queryClient.invalidateQueries({ queryKey: [KEY], exact: true });
      queryClient.invalidateQueries({ queryKey: [SALES_KEYS.quotes] });
    },
  });
}
