/**
 * Demandes de devis reçues du site web.
 */
"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiClient } from "@/lib/api/client";
import type { Tone } from "@/lib/utils";

export const WEB_REQUESTS_KEY = ["web-requests"];

export type WebRequestStatus = "new" | "in_progress" | "quoted" | "closed";

export interface WebRequestItem {
  product_name: string;
  product_reference: string | null;
  unit_label: string | null;
  unit_code: string | null;
  quantity: number;
  note: string | null;
}

export interface WebRequest {
  id: number;
  reference: string;
  status: WebRequestStatus;
  requested_at: string;
  full_name: string;
  company_name: string | null;
  customer_type: string | null;
  phone: string;
  email: string | null;
  city: string | null;
  locality: string | null;
  response_channel: string | null;
  delivery_requested: boolean;
  delivery_location: string | null;
  notes: string | null;
  items: WebRequestItem[];
  quote: { id: number; reference: string; status: string } | null;
}

export const WEB_REQUEST_STATUS: Record<WebRequestStatus, { label: string; tone: Tone }> = {
  new: { label: "Nouvelle", tone: "warning" },
  in_progress: { label: "En cours", tone: "info" },
  quoted: { label: "Devis établi", tone: "success" },
  closed: { label: "Sans suite", tone: "neutral" },
};

/** Demandes à traiter les plus récentes, et leur nombre total. */
export function useOpenWebRequests(limit = 8, enabled = true) {
  return useQuery({
    enabled,
    queryKey: [...WEB_REQUESTS_KEY, "open", limit],
    queryFn: async (): Promise<{ items: WebRequest[]; total: number }> => {
      const res = await apiClient.get("/sales/web-requests", {
        params: { status: "open", limit },
      });
      return { items: res.data, total: Number(res.headers["x-total-count"]) || 0 };
    },
    staleTime: 30_000,
    refetchInterval: 60_000,
  });
}

export function useWebRequest(requestId: number | null) {
  return useQuery({
    queryKey: [...WEB_REQUESTS_KEY, "detail", requestId],
    queryFn: async (): Promise<WebRequest> =>
      (await apiClient.get(`/sales/web-requests/${requestId}`)).data,
    enabled: !!requestId,
    staleTime: 0,
  });
}

export function useUpdateWebRequest() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, status }: { id: number; status: WebRequestStatus }) =>
      (await apiClient.patch(`/sales/web-requests/${id}`, { status })).data,
    onSettled: () => queryClient.invalidateQueries({ queryKey: WEB_REQUESTS_KEY }),
  });
}

/** Devis brouillon prérempli ; rend le devis existant s'il y en a un. */
export function useCreateQuoteFromRequest() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: number): Promise<{ quote_id: number; quote_reference: string }> =>
      (await apiClient.post(`/sales/web-requests/${id}/quote`)).data,
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: WEB_REQUESTS_KEY });
      queryClient.invalidateQueries({ queryKey: ["sales-quotes"] });
      queryClient.invalidateQueries({ queryKey: ["partners"] });
    },
  });
}
