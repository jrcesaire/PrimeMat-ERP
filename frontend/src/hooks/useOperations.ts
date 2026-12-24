/**
 * Hooks des modules opérationnels — facturation, paiements,
 * livraison, dépenses.
 */
"use client";

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { fetchAll } from "@/lib/api/fetch-all";

export const OPERATIONS_KEYS = {
  invoices: "invoices",
  billableOrders: "invoicing-billable-orders",
  payments: "payments",
  deliveries: "deliveries",
  expenses: "expenses",
  journals: "journals",
};

// --- Types minimaux (réponses API) ---
export interface InvoiceLine {
  id: number;
  invoice_id: number;
  product_id: number | null;
  variant_id?: number | null;
  variant_name?: string | null;
  /** Titre de la section du document. */
  section_name?: string | null;
  description: string | null;
  quantity: number;
  sell_by_length: boolean;
  unit_price: number;
  discount_percent: number;
  subtotal: number;
  /** Position : ≥ 9998 = forfait de pied (remise, expédition). */
  position?: number;
  cuts?: { id: number; quantity: number; length: number }[];
}

export interface Invoice {
  id: number;
  reference: string;
  order_id: number | null;
  partner_id: number;
  billing_address?: string | null;
  delivery_address?: string | null;
  status: string;
  invoice_date: string;
  due_date: string | null;
  currency_code: string;
  amount_untaxed: number;
  tax_percent?: number;
  tax_amount: number;
  amount_total: number;
  paid_amount: number;
  notes?: string | null;
  lines: InvoiceLine[];
}

export interface Payment {
  id: number;
  reference: string;
  payment_type: string;
  direction: string;
  partner_id: number | null;
  invoice_id: number | null;
  method: string;
  journal_code: string | null;
  amount: number;
  payment_date: string;
  status: string;
}

export interface DeliveryReturnLine {
  id: number;
  delivery_line_id: number;
  quantity: number;
  unit_price: number;
  tax_rate: number;
  amount_untaxed: number;
  tax_amount: number;
}

export interface DeliveryReturn {
  id: number;
  delivery_id: number;
  credit_note_id: number | null;
  credit_note_reference: string | null;
  reason: string | null;
  returned_at: string;
  amount_untaxed: number;
  tax_amount: number;
  amount_total: number;
  lines: DeliveryReturnLine[];
}

export interface DeliveryNote {
  id: number;
  reference: string;
  order_id: number | null;
  partner_id: number;
  status: string;
  delivery_date?: string | null;
  expected_date: string | null;
  shipped_date: string | null;
  delivered_date: string | null;
  /** Bon planifié automatiquement après encaissement d'une facture. */
  is_planned?: boolean;
  /** Vrai quand la date prévue est volontairement « à préciser ». */
  date_to_confirm?: boolean;
  /** Facture à l'origine de la planification (traçabilité). */
  source_invoice_reference?: string | null;
  /** Horodatage de la sortie de stock et, le cas échéant, du retour. */
  stock_consumed_at?: string | null;
  stock_returned_at?: string | null;
  returns?: DeliveryReturn[];
  lines?: {
    id: number;
    product_id: number | null;
    variant_id?: number | null;
    variant_name?: string | null;
    description: string | null;
    quantity_ordered: number;
    quantity: number;
    quantity_delivered?: number;
    quantity_returned?: number;
    unit: string | null;
  }[];
}

export interface Expense {
  id: number;
  reference: string;
  label: string;
  category: string;
  amount: number;
  expense_date: string | null;
  payment_method: string;
  supplier_id: number | null;
  notes: string | null;
}

// --- Factures ---
/** Factures d'une commande (aucune requête sans commande). */
export function useOrderInvoices(orderId?: number | null) {
  return useQuery({
    queryKey: [OPERATIONS_KEYS.invoices, "order", orderId ?? null],
    queryFn: () =>
      fetchAll<Invoice>("/invoicing/invoices", { order_id: orderId }),
    enabled: !!orderId,
  });
}

/** Factures restant à encaisser, en tout ou partie. */
export function useUnpaidInvoices() {
  return useQuery({
    queryKey: [OPERATIONS_KEYS.invoices, "unpaid"],
    queryFn: () => fetchAll<Invoice>("/invoicing/invoices", { unpaid: true }),
  });
}
/** Page de résultats renvoyée par les listes paginées (lot L1). */
export interface PageResult<T> {
  items: T[];
  total: number;
}

/**
 * Liste paginée de factures : le total vient de l'en-tête `X-Total-Count`.
 *
 * `useInvoices()` reste disponible pour les écrans qui ont besoin de la liste
 * complète (tableau de bord, sélecteurs) ; cette version sert aux tableaux
 * paginés.
 */
export function useInvoicesPage({
  page = 1,
  pageSize = 20,
  q,
  sort,
  order = "desc",
}: {
  page?: number;
  pageSize?: number;
  q?: string;
  sort?: string | null;
  order?: "asc" | "desc";
} = {}) {
  return useQuery({
    queryKey: [OPERATIONS_KEYS.invoices, "page", page, pageSize, q ?? "", sort ?? "", order],
    queryFn: async (): Promise<PageResult<Invoice>> => {
      const params: Record<string, string | number> = {
        skip: (page - 1) * pageSize,
        limit: pageSize,
      };
      if (q && q.trim().length >= 2) params.q = q.trim();
      if (sort) {
        params.sort = sort;
        params.order = order;
      }
      const res = await apiClient.get("/invoicing/invoices", { params });
      const raw = Number(res.headers["x-total-count"]);
      return {
        items: res.data as Invoice[],
        total: Number.isFinite(raw) ? raw : (res.data as Invoice[]).length,
      };
    },
  });
}



/** Encours facturé (lot L7) — agrégats calculés côté serveur. */
export interface InvoiceSummary {
  total_due: number;
  overdue_amount: number;
  overdue_count: number;
  by_status: Record<string, number>;
}

export function useInvoiceSummary() {
  return useQuery({
    queryKey: [OPERATIONS_KEYS.invoices, "summary"],
    queryFn: async (): Promise<InvoiceSummary> => {
      const res = await apiClient.get("/invoicing/invoices/summary");
      return res.data;
    },
    staleTime: 60_000,
  });
}

export function useInvoice(invoiceId: number) {
  return useQuery({
    queryKey: [OPERATIONS_KEYS.invoices, invoiceId],
    queryFn: async (): Promise<Invoice> => {
      const res = await apiClient.get(`/invoicing/invoices/${invoiceId}`);
      return res.data;
    },
    enabled: !!invoiceId,
  });
}

export interface BillableOrder {
  id: number;
  reference: string;
  partner_id: number;
  /** Statut de la commande : `draft`, `confirmed`, `reserved`… */
  status: string;
  order_date: string;
  currency_code: string;
  amount_total: number;
  invoiced_amount: number;
  remaining_amount: number;
}

/**
 * Commandes restant à facturer.
 *
 * Le backend écarte les commandes annulées/retournées, les ventes comptoir et
 * celles déjà entièrement facturées, puis calcule le reste **avant** la limite :
 * la liste est donc déjà triée de la plus récente à la plus ancienne, sans
 * dépendre d'une seconde requête sur les factures.
 */
export function useBillableOrders() {
  return useQuery({
    queryKey: [OPERATIONS_KEYS.billableOrders],
    queryFn: async (): Promise<BillableOrder[]> => {
      const res = await apiClient.get("/invoicing/invoices/billable-orders");
      return res.data;
    },
  });
}

export function useCreateInvoiceFromOrder() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      orderId,
      dueDays = 0,
      mode = "full",
      value = null,
      post = false,
    }: {
      orderId: number;
      dueDays?: number;
      /** "full" : totale/solde — "down_payment_percent" / "down_payment_fixed" : acompte */
      mode?: "full" | "down_payment_percent" | "down_payment_fixed";
      value?: number | null;
      post?: boolean;
    }): Promise<Invoice> => {
      const res = await apiClient.post("/invoicing/invoices/from-order", {
        order_id: orderId,
        due_days: dueDays,
        mode,
        value,
        post,
      });
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [OPERATIONS_KEYS.invoices] });
      queryClient.invalidateQueries({
        queryKey: [OPERATIONS_KEYS.billableOrders],
      });
      queryClient.invalidateQueries({ queryKey: ["sales-orders"] });
    },
  });
}

/** Résultat du parcours « Créer facture » depuis un devis. */
export interface QuoteInvoiceResult {
  quote_id: number;
  quote_reference: string;
  order_id: number;
  order_reference: string;
  invoice_id: number;
  invoice_reference: string;
  invoice_status: string;
  created: boolean;
}

/**
 * Crée la facture d'un devis confirmé (parcours de vente, étape 2).
 *
 * Idempotent côté serveur : si la commande liée est déjà facturée, la facture
 * existante est renvoyée avec `created = false` — le bouton sert alors de
 * « Voir la facture ».
 */
export function useCreateInvoiceFromQuote() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      quoteId,
      mode = "full",
      value = null,
      dueDays = 0,
      post = false,
      creditOverride = false,
    }: {
      quoteId: number;
      mode?: "full" | "down_payment_percent" | "down_payment_fixed";
      value?: number | null;
      dueDays?: number;
      post?: boolean;
      creditOverride?: boolean;
    }): Promise<QuoteInvoiceResult> => {
      const res = await apiClient.post(`/sales/quotes/${quoteId}/invoice`, {
        mode,
        value,
        due_days: dueDays,
        post,
        credit_override: creditOverride,
      });
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [OPERATIONS_KEYS.invoices] });
      queryClient.invalidateQueries({
        queryKey: [OPERATIONS_KEYS.billableOrders],
      });
      queryClient.invalidateQueries({ queryKey: ["sales-orders"] });
    },
  });
}

/** Ligne de facture envoyée à l'édition (même anatomie que la ligne de devis). */
export interface InvoiceLineInput {
  product_id?: number | null;
  variant_id?: number | null;
  variant_value_ids?: number[];
  description?: string | null;
  quantity?: number;
  unit?: string | null;
  sell_by_length?: boolean;
  unit_price?: number;
  discount_percent?: number;
  cuts?: { quantity: number; length: number; unit_price?: number | null }[];
}

/** Corps de `PUT /invoicing/invoices/{id}` — facture brouillon uniquement. */
export interface InvoiceUpdatePayload {
  partner_id?: number;
  invoice_date?: string;
  due_date?: string | null;
  notes?: string | null;
  billing_address?: string | null;
  delivery_address?: string | null;
  tax_percent?: number;
  discount_amount?: number;
  shipping_amount?: number;
  lines?: InvoiceLineInput[];
}

/**
 * Édite une facture **brouillon** (lignes, remise, expédition, adresses).
 *
 * Le serveur refuse une facture confirmée : il faut d'abord la remettre en
 * brouillon (`useResetInvoiceToDraft`), qui supprime son écriture comptable.
 */
export function useUpdateInvoice() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      id,
      data,
    }: {
      id: number;
      data: InvoiceUpdatePayload;
    }): Promise<Invoice> => {
      const res = await apiClient.put(`/invoicing/invoices/${id}`, data);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [OPERATIONS_KEYS.invoices] });
      queryClient.invalidateQueries({
        queryKey: [OPERATIONS_KEYS.billableOrders],
      });
      queryClient.invalidateQueries({ queryKey: ["sales-orders"] });
    },
  });
}

/** Confirme une facture brouillon (brouillon → comptabilisée). */
export function usePostInvoice() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (invoiceId: number): Promise<Invoice> => {
      const res = await apiClient.post(`/invoicing/invoices/${invoiceId}/post`);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [OPERATIONS_KEYS.invoices] });
      queryClient.invalidateQueries({
        queryKey: [OPERATIONS_KEYS.billableOrders],
      });
    },
  });
}

/** Remet une facture confirmée en brouillon (refusé si un paiement existe). */
export function useResetInvoiceToDraft() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (invoiceId: number): Promise<Invoice> => {
      const res = await apiClient.post(
        `/invoicing/invoices/${invoiceId}/reset-to-draft`
      );
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [OPERATIONS_KEYS.invoices] });
    },
  });
}

/** Annule une facture non payée (la commande redevient facturable). */
export function useCancelInvoice() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (invoiceId: number): Promise<Invoice> => {
      const res = await apiClient.post(`/invoicing/invoices/${invoiceId}/cancel`);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [OPERATIONS_KEYS.invoices] });
      queryClient.invalidateQueries({
        queryKey: [OPERATIONS_KEYS.billableOrders],
      });
    },
  });
}

/** Supprime une facture (brouillon uniquement — cascade serveur). */
export function useDeleteInvoice() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (invoiceId: number): Promise<void> => {
      await apiClient.delete(`/invoicing/invoices/${invoiceId}`);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [OPERATIONS_KEYS.invoices] });
      queryClient.invalidateQueries({
        queryKey: [OPERATIONS_KEYS.billableOrders],
      });
      queryClient.invalidateQueries({ queryKey: ["sales-orders"] });
    },
  });
}

// --- Paiements ---
export function usePayments(invoiceId?: number) {
  return useQuery({
    queryKey: [OPERATIONS_KEYS.payments, invoiceId ?? "all"],
    queryFn: () =>
      fetchAll<Payment>("/payments/payments", { invoice_id: invoiceId }),
  });
}

export function usePayment(paymentId: number) {
  return useQuery({
    queryKey: [OPERATIONS_KEYS.payments, "detail", paymentId],
    queryFn: async (): Promise<Payment> => {
      const res = await apiClient.get(`/payments/payments/${paymentId}`);
      return res.data;
    },
    enabled: !!paymentId,
  });
}

/**
 * Liste paginée de paiements (lot L1) : total lu dans `X-Total-Count`.
 * `usePayments()` reste utilisé par la fiche facture (paiements liés).
 */
export function usePaymentsPage({
  page = 1,
  pageSize = 20,
  q,
  sort,
  order = "desc",
}: {
  page?: number;
  pageSize?: number;
  q?: string;
  sort?: string | null;
  order?: "asc" | "desc";
} = {}) {
  return useQuery({
    queryKey: [OPERATIONS_KEYS.payments, "page", page, pageSize, q ?? "", sort ?? "", order],
    queryFn: async (): Promise<PageResult<Payment>> => {
      const params: Record<string, string | number> = {
        skip: (page - 1) * pageSize,
        limit: pageSize,
      };
      if (q && q.trim().length >= 2) params.q = q.trim();
      if (sort) {
        params.sort = sort;
        params.order = order;
      }
      const res = await apiClient.get("/payments/payments", { params });
      const raw = Number(res.headers["x-total-count"]);
      return {
        items: res.data as Payment[],
        total: Number.isFinite(raw) ? raw : (res.data as Payment[]).length,
      };
    },
  });
}

export function useCreatePayment() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (data: {
      partner_id: number;
      invoice_id?: number | null;
      method?: string;
      amount: number;
      payment_date?: string;
      journal_code?: string | null;
      direction?: string;
      notes?: string;
    }): Promise<Payment> => {
      const res = await apiClient.post("/payments/payments", data);
      return res.data;
    },
    onSuccess: (payment) => {
      queryClient.invalidateQueries({ queryKey: [OPERATIONS_KEYS.payments] });
      queryClient.invalidateQueries({ queryKey: [OPERATIONS_KEYS.invoices] });
      if (payment.invoice_id) {
        queryClient.invalidateQueries({
          queryKey: [OPERATIONS_KEYS.invoices, payment.invoice_id],
        });
      }
    },
  });
}

/**
 * Remet un paiement en brouillon — révocation (facture + écriture
 * comptable), étape préalable à sa suppression.
 */
export function useBackToDraftPayment() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (paymentId: number): Promise<Payment> => {
      const res = await apiClient.post(
        `/payments/payments/${paymentId}/back-to-draft`
      );
      return res.data;
    },
    onSuccess: (payment) => {
      queryClient.invalidateQueries({ queryKey: [OPERATIONS_KEYS.payments] });
      queryClient.invalidateQueries({ queryKey: [OPERATIONS_KEYS.invoices] });
      if (payment.invoice_id) {
        queryClient.invalidateQueries({
          queryKey: [OPERATIONS_KEYS.invoices, payment.invoice_id],
        });
      }
    },
  });
}

/**
 * Re-confirme un paiement en brouillon — symétrique de
 * ``useBackToDraftPayment`` (recrédite la facture + écriture comptable).
 */
export function useConfirmPayment() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (paymentId: number): Promise<Payment> => {
      const res = await apiClient.post(`/payments/payments/${paymentId}/confirm`);
      return res.data;
    },
    onSuccess: (payment) => {
      queryClient.invalidateQueries({ queryKey: [OPERATIONS_KEYS.payments] });
      queryClient.invalidateQueries({ queryKey: [OPERATIONS_KEYS.invoices] });
      if (payment.invoice_id) {
        queryClient.invalidateQueries({
          queryKey: [OPERATIONS_KEYS.invoices, payment.invoice_id],
        });
      }
    },
  });
}

/** Supprime un paiement (brouillon uniquement — cascade serveur). */
export function useDeletePayment() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (paymentId: number): Promise<void> => {
      await apiClient.delete(`/payments/payments/${paymentId}`);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [OPERATIONS_KEYS.payments] });
      queryClient.invalidateQueries({ queryKey: [OPERATIONS_KEYS.invoices] });
    },
  });
}

// --- Clôture de vente (dernière étape du parcours de vente) ---
export function useCloseOrder() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (orderId: number) => {
      const res = await apiClient.post(`/sales/orders/${orderId}/close`);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["sales-orders"] });
      queryClient.invalidateQueries({ queryKey: [OPERATIONS_KEYS.invoices] });
      queryClient.invalidateQueries({ queryKey: [OPERATIONS_KEYS.deliveries] });
    },
  });
}

// --- Journaux comptables (registres caisse / banque / Mobile Money…) ---
export interface Journal {
  id: number;
  code: string;
  name: string;
  journal_type: string;
  is_active: boolean;
}

export function useJournals() {
  return useQuery({
    queryKey: [OPERATIONS_KEYS.journals],
    queryFn: async (): Promise<Journal[]> => {
      const res = await apiClient.get("/accounting/journals");
      return res.data;
    },
    staleTime: 5 * 60_000,
  });
}

// --- Livraisons ---
export function useDeliveryNotes(orderId?: number) {
  return useQuery({
    queryKey: [OPERATIONS_KEYS.deliveries, orderId ?? "all"],
    queryFn: () =>
      fetchAll<DeliveryNote>("/delivery/notes", { order_id: orderId }),
  });
}

export function useDeliveryNote(deliveryId: number) {
  return useQuery({
    queryKey: [OPERATIONS_KEYS.deliveries, deliveryId],
    queryFn: async (): Promise<DeliveryNote> => {
      const res = await apiClient.get(`/delivery/notes/${deliveryId}`);
      return res.data;
    },
    enabled: !!deliveryId,
  });
}

export function useCreateDeliveryFromOrder() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (data: {
      order_id: number;
      expected_date?: string | null;
      notes?: string | null;
    }): Promise<DeliveryNote> => {
      const res = await apiClient.post("/delivery/notes/from-order", data);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [OPERATIONS_KEYS.deliveries] });
    },
  });
}

export function useUpdateDeliveryStatus() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      deliveryId,
      status,
    }: {
      deliveryId: number;
      status: string;
    }): Promise<DeliveryNote> => {
      const res = await apiClient.post(`/delivery/notes/${deliveryId}/status`, {
        status,
      });
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [OPERATIONS_KEYS.deliveries] });
    },
  });
}

/** Remet un bon de livraison au brouillon (préalable à la suppression). */
export function useBackToDraftDelivery() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (deliveryId: number): Promise<DeliveryNote> => {
      const res = await apiClient.post(
        `/delivery/notes/${deliveryId}/back-to-draft`
      );
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [OPERATIONS_KEYS.deliveries] });
      queryClient.invalidateQueries({ queryKey: ["sales-orders"] });
    },
  });
}

/** Retourne la marchandise d'un BL livré et réintègre le stock. */
export function useReturnDelivery() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      deliveryId,
      reason,
      lines,
    }: {
      deliveryId: number;
      reason?: string | null;
      lines?: { line_id: number; quantity: number }[];
    }): Promise<DeliveryNote> => {
      const res = await apiClient.post(
        `/delivery/notes/${deliveryId}/return`,
        { reason: reason ?? null, lines: lines ?? null },
      );
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [OPERATIONS_KEYS.deliveries] });
      queryClient.invalidateQueries({ queryKey: ["stock"] });
      queryClient.invalidateQueries({ queryKey: ["stock-levels"] });
      queryClient.invalidateQueries({ queryKey: ["sales-orders"] });
    },
  });
}

/** Supprime un bon de livraison (brouillon uniquement — cascade serveur). */
export function useDeleteDelivery() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (deliveryId: number): Promise<void> => {
      await apiClient.delete(`/delivery/notes/${deliveryId}`);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [OPERATIONS_KEYS.deliveries] });
      queryClient.invalidateQueries({ queryKey: ["sales-orders"] });
    },
  });
}

// --- Dépenses ---
export function useExpenses() {
  return useQuery({
    queryKey: [OPERATIONS_KEYS.expenses],
    queryFn: () => fetchAll<Expense>("/finance/expenses"),
  });
}

export function useExpense(expenseId: number) {
  return useQuery({
    queryKey: [OPERATIONS_KEYS.expenses, expenseId],
    queryFn: async (): Promise<Expense> => {
      const res = await apiClient.get(`/finance/expenses/${expenseId}`);
      return res.data;
    },
    enabled: !!expenseId,
  });
}

export function useCreateExpense() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (data: {
      label: string;
      category?: string;
      amount: number;
      expense_date?: string | null;
      payment_method?: string;
      notes?: string | null;
    }): Promise<Expense> => {
      const res = await apiClient.post("/finance/expenses", data);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [OPERATIONS_KEYS.expenses] });
    },
  });
}
