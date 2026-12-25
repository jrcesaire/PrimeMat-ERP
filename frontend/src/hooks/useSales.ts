/**
 * Hooks pour le module Ventes — devis, commandes.
 */
"use client";

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { fetchAll } from "@/lib/api/fetch-all";
import { usePagedList } from "@/hooks/usePagedList";
import {
  Quote,
  SalesOrder,
  QuoteCreate,
  QuoteUpdate,
  SalesOrderCreate,
  SalesOrderUpdate,
} from "@/lib/types";
import { PURCHASES_KEYS } from "@/hooks/usePurchases";
import { STOCK_KEYS } from "@/hooks/useStock";

export const SALES_KEYS = {
  quotes: "sales-quotes",
  orders: "sales-orders",
  posSales: "sales-pos",
};

// --- Quotes ---
/** Page, recherche et statut d'une liste de documents de vente. */
export interface SalesListQuery {
  page?: number;
  pageSize?: number;
  /** Référence, nom ou téléphone du client. */
  search?: string;
  status?: string | null;
}

/** Une page de devis : recherche, filtre et total calculés par le serveur. */
export function useQuotesPage({ status, ...query }: SalesListQuery) {
  return usePagedList<Quote>({
    queryKey: [SALES_KEYS.quotes],
    endpoint: "/sales/quotes",
    filters: { status },
    ...query,
  });
}

/** Une page de commandes : recherche, filtre et total calculés par le serveur. */
export function useOrdersPage({ status, ...query }: SalesListQuery) {
  return usePagedList<SalesOrder>({
    queryKey: [SALES_KEYS.orders],
    endpoint: "/sales/orders",
    filters: { status },
    ...query,
  });
}

export function useQuote(quoteId: number) {
  return useQuery({
    queryKey: [SALES_KEYS.quotes, quoteId],
    queryFn: async (): Promise<Quote> => {
      const res = await apiClient.get(`/sales/quotes/${quoteId}`);
      return res.data;
    },
    enabled: !!quoteId,
  });
}

export function useCreateQuote() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (data: QuoteCreate): Promise<Quote> => {
      const res = await apiClient.post("/sales/quotes", data);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [SALES_KEYS.quotes] });
    },
  });
}

/** Valide un devis : la commande est confirmée et le stock réservé. */
export function useConfirmQuote() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      quoteId,
      creditOverride = false,
    }: {
      quoteId: number;
      creditOverride?: boolean;
    }): Promise<SalesOrder> => {
      const res = await apiClient.post(
        `/sales/quotes/${quoteId}/confirm`,
        null,
        { params: creditOverride ? { credit_override: true } : undefined },
      );
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [SALES_KEYS.quotes] });
      queryClient.invalidateQueries({ queryKey: [SALES_KEYS.orders] });
      queryClient.invalidateQueries({ queryKey: [STOCK_KEYS.levels] });
    },
  });
}

export function useUpdateQuote() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      id,
      data,
    }: {
      id: number;
      data: QuoteUpdate;
    }): Promise<Quote> => {
      const res = await apiClient.put(`/sales/quotes/${id}`, data);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [SALES_KEYS.quotes] });
      // L'accord en ligne du client ne vaut que pour la version qu'il a lue.
      queryClient.invalidateQueries({ queryKey: ["quote-share"] });
    },
  });
}

export function useDeleteQuote() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (quoteId: number): Promise<void> => {
      await apiClient.delete(`/sales/quotes/${quoteId}`);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [SALES_KEYS.quotes] });
    },
  });
}

/** Remet un devis au brouillon (annule la commande, libère le stock réservé). */
/** Transition d'un devis qui touche aussi sa commande, le stock et les achats. */
function useQuoteTransition(path: "cancel" | "back-to-draft") {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (quoteId: number): Promise<Quote> => {
      const res = await apiClient.post(`/sales/quotes/${quoteId}/${path}`);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [STOCK_KEYS.levels] });
      queryClient.invalidateQueries({ queryKey: [SALES_KEYS.quotes] });
      queryClient.invalidateQueries({ queryKey: [SALES_KEYS.orders] });
      queryClient.invalidateQueries({ queryKey: [PURCHASES_KEYS.orders] });
    },
  });
}

/** Annule un devis confirmé, non facturé. */
export function useCancelQuote() {
  return useQuoteTransition("cancel");
}

/** Remet un devis annulé au brouillon. */
export function useQuoteBackToDraft() {
  return useQuoteTransition("back-to-draft");
}

export function useUpdateOrder() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      id,
      data,
    }: {
      id: number;
      data: SalesOrderUpdate;
    }): Promise<SalesOrder> => {
      const res = await apiClient.put(`/sales/orders/${id}`, data);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [SALES_KEYS.orders] });
    },
  });
}

export function useDeleteOrder() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (orderId: number): Promise<void> => {
      await apiClient.delete(`/sales/orders/${orderId}`);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [SALES_KEYS.orders] });
    },
  });
}

/** Remet une commande confirmée au brouillon (libère les réservations). */
export function useOrderBackToDraft() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (orderId: number): Promise<SalesOrder> => {
      const res = await apiClient.post(`/sales/orders/${orderId}/back-to-draft`);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [SALES_KEYS.orders] });
      queryClient.invalidateQueries({ queryKey: [STOCK_KEYS.levels] });
    },
  });
}

// --- Orders ---
/** Toutes les commandes confirmées (à livrer, à approvisionner). */
export function useConfirmedOrders() {
  return useQuery({
    queryKey: [SALES_KEYS.orders, "confirmed"],
    queryFn: () =>
      fetchAll<SalesOrder>("/sales/orders", { status: "confirmed" }),
  });
}

/** Commande issue d'un devis (`null` si le devis n'en a pas). */
export function useQuoteOrder(quoteId?: number | null) {
  return useQuery({
    queryKey: [SALES_KEYS.orders, "quote", quoteId ?? null],
    queryFn: async (): Promise<SalesOrder | null> => {
      const res = await apiClient.get("/sales/orders", {
        params: { quote_id: quoteId, limit: 1 },
      });
      return res.data[0] ?? null;
    },
    enabled: !!quoteId,
  });
}

export function useOrder(orderId: number) {
  return useQuery({
    queryKey: [SALES_KEYS.orders, orderId],
    queryFn: async (): Promise<SalesOrder> => {
      const res = await apiClient.get(`/sales/orders/${orderId}`);
      return res.data;
    },
    enabled: !!orderId,
  });
}

export function useCreateOrder() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (data: SalesOrderCreate): Promise<SalesOrder> => {
      const res = await apiClient.post("/sales/orders", data);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [SALES_KEYS.orders] });
    },
  });
}

/** Confirme une commande : contrôle du crédit et réservation du stock. */
export function useConfirmOrder() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      orderId,
      creditOverride = false,
    }: {
      orderId: number;
      creditOverride?: boolean;
    }): Promise<SalesOrder> => {
      const res = await apiClient.post(`/sales/orders/${orderId}/confirm`, null, {
        params: creditOverride ? { credit_override: true } : undefined,
      });
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [STOCK_KEYS.levels] });
      queryClient.invalidateQueries({ queryKey: [SALES_KEYS.orders] });
    },
  });
}

// --- Point de vente (historique) ---
export interface PosSaleRow {
  id: number;
  reference: string;
  created_at: string;
  partner_name: string | null;
  items_count: number;
  amount_total: number;
  currency_code: string;
  status: string;
  payment_method: string | null;
}

export interface PosSalesPage {
  items: PosSaleRow[];
  total: number;
}

/** Historique des ventes comptoir — paginé, plus récent d'abord. */
export function usePosSales(page = 1, pageSize = 15) {
  return useQuery({
    queryKey: [SALES_KEYS.posSales, page],
    queryFn: async (): Promise<PosSalesPage> => {
      const skip = (page - 1) * pageSize;
      const res = await apiClient.get(
        `/sales/pos/sales?skip=${skip}&limit=${pageSize}`,
      );
      return res.data;
    },
  });
}

export interface PosSaleLine {
  product_id: number | null;
  description: string | null;
  variant_name: string | null;
  quantity: number;
  unit: string | null;
  unit_price: number;
  discount_percent: number;
  subtotal: number;
}

/** Détail d'une vente comptoir (consultation seule — sans effet de bord). */
export interface PosSaleDetail {
  id: number;
  reference: string;
  created_at: string;
  order_date: string;
  status: string;
  currency_code: string;
  amount_untaxed: number;
  amount_total: number;
  archived: boolean;
  partner: { id: number; name: string } | null;
  lines: PosSaleLine[];
  invoice: { id: number; reference: string; status: string } | null;
  payment: {
    id: number;
    reference: string;
    method: string;
    amount: number;
    change_amount: number;
  } | null;
}

/** Détail d'une vente comptoir. */
export function usePosSale(orderId: number | null) {
  return useQuery({
    queryKey: [SALES_KEYS.posSales, "detail", orderId],
    queryFn: async (): Promise<PosSaleDetail> => {
      const res = await apiClient.get(`/sales/pos/sales/${orderId}`);
      return res.data;
    },
    enabled: orderId != null,
  });
}

/** Archive une vente comptoir (masquage d'historique — comptabilité conservée). */
export function useArchivePosSale() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (
      orderId: number,
    ): Promise<{ id: number; reference: string; archived: boolean }> => {
      const res = await apiClient.post(`/sales/pos/sales/${orderId}/archive`);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [SALES_KEYS.posSales] });
    },
  });
}
