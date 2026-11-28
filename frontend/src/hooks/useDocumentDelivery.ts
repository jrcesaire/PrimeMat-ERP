/**
 * Hooks de diffusion documentaire (lot L3).
 *
 * - `useNotificationStatus` : ce qui est réellement configuré (e-mail,
 *   WhatsApp). L'écran d'envoi s'en sert pour proposer le bon bouton ;
 * - `useSendInvoice` : envoi (ou repli manuel) d'une facture ;
 * - `useInvoiceDeliveries` : historique des envois d'une facture.
 */
"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiClient } from "@/lib/api/client";

export const DELIVERY_KEYS = {
  status: "notification-status",
  deliveries: "document-deliveries",
  invoices: "invoices",
};

export interface NotificationStatus {
  email: { configured: boolean; dry_run: boolean; from: string | null };
  whatsapp: {
    configured: boolean;
    mode: string;
    template_invoice: string | null;
    template_lang: string;
    window_hours: number;
  };
  public_links: { configured: boolean };
  fallback: string;
}

export type DeliveryChannel = "email" | "whatsapp";

export interface DocumentDelivery {
  id: number;
  channel: DeliveryChannel;
  mode: string | null;
  status: string;
  recipient: string | null;
  provider_ref: string | null;
  error: string | null;
  created_at: string | null;
}

export interface SendResult {
  mode: "send" | "manual";
  channel: DeliveryChannel;
  reason: string | null;
  message: string | null;
  recipient: string | null;
  whatsapp_mode: string | null;
  template: string | null;
  delivery: DocumentDelivery | null;
  pdf_url: string;
}

/** État des canaux d'envoi (mis en cache 5 minutes). */
export function useNotificationStatus() {
  return useQuery({
    queryKey: [DELIVERY_KEYS.status],
    queryFn: async (): Promise<NotificationStatus> => {
      const res = await apiClient.get("/core/notifications/status");
      return res.data;
    },
    staleTime: 5 * 60_000,
  });
}

/** Envoi d'une facture : la réponse dit si l'envoi a eu lieu ou s'il faut le PDF. */
export function useSendInvoice() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      invoiceId,
      channel,
      message,
    }: {
      invoiceId: number;
      channel: DeliveryChannel;
      message?: string;
    }): Promise<SendResult> => {
      const res = await apiClient.post(`/invoicing/invoices/${invoiceId}/send`, {
        channel,
        message: message?.trim() ? message : undefined,
      });
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [DELIVERY_KEYS.deliveries] });
      queryClient.invalidateQueries({ queryKey: [DELIVERY_KEYS.invoices] });
    },
  });
}

/** Envoi d'un devis (même contrat que la facture). */
export function useSendQuote() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      quoteId,
      channel,
      message,
    }: {
      quoteId: number;
      channel: DeliveryChannel;
      message?: string;
    }): Promise<SendResult> => {
      const res = await apiClient.post(`/sales/quotes/${quoteId}/send`, {
        channel,
        message: message?.trim() ? message : undefined,
      });
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [DELIVERY_KEYS.deliveries] });
      queryClient.invalidateQueries({ queryKey: ["sales-quotes"] });
    },
  });
}

/** Configuration éditable des canaux (Paramètres > Communications). */
export interface CommunicationConfig {
  email_enabled: boolean;
  smtp_host: string;
  smtp_port: number;
  smtp_from: string;
  smtp_from_name: string;
  smtp_tls: boolean;
  smtp_user: string;
  smtp_password: string;
  whatsapp_mode: string;
  wa_phone_number_id: string;
  wa_business_account_id: string;
  wa_template_invoice: string;
  wa_template_lang: string;
  wa_default_country: string;
  wa_access_token: string;
  wa_app_secret: string;
  wa_verify_token: string;
  public_base_url: string;
  email_configured: boolean;
  whatsapp_configured: boolean;
}

/** Lit la configuration (secrets masqués par le backend). */
export function useCommunicationSettings() {
  return useQuery({
    queryKey: [DELIVERY_KEYS.status, "settings"],
    queryFn: async (): Promise<CommunicationConfig> => {
      const res = await apiClient.get("/core/notifications/settings");
      return res.data;
    },
  });
}

/** Enregistre la configuration ; les champs secrets masqués sont ignorés. */
export function useUpdateCommunicationSettings() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (payload: Partial<CommunicationConfig>): Promise<CommunicationConfig> => {
      const res = await apiClient.put("/core/notifications/settings", payload);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [DELIVERY_KEYS.status] });
    },
  });
}

/** Historique des envois d'une facture. */
export function useInvoiceDeliveries(invoiceId: number | null | undefined) {
  return useQuery({
    queryKey: [DELIVERY_KEYS.deliveries, "invoice", invoiceId ?? "none"],
    queryFn: async (): Promise<DocumentDelivery[]> => {
      const res = await apiClient.get(`/invoicing/invoices/${invoiceId}/deliveries`);
      return res.data;
    },
    enabled: !!invoiceId,
  });
}
