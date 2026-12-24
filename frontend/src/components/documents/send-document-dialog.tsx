/**
 * Dialogue d'envoi d'un document (lot L3).
 *
 * Principe : **jamais d'impasse**. Si le canal n'est pas configuré (ou si le
 * client n'a pas de coordonnées valides), le dialogue propose le
 * téléchargement du PDF et l'envoi manuel — la configuration se fait dans les
 * paramètres de l'application, pas ici.
 */
"use client";

import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, Download, Loader2, Mail, MessageCircle, Send } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  useNotificationStatus,
  useSendInvoice,
  useSendQuote,
  type DeliveryChannel,
  type SendResult,
} from "@/hooks/useDocumentDelivery";
import { formatPhoneDisplay, normalizePhone } from "@/lib/phone";
import { cn } from "@/lib/utils";

interface SendDocumentDialogProps {
  open: boolean;
  onClose: () => void;
  /** Identifiant du document envoyé. */
  documentId: number;
  reference: string;
  /** Type de document : facture (défaut) ou devis. */
  docType?: "invoice" | "quote";
  /** Téléchargement du PDF (dépend du type de document). */
  onDownload: () => void;
  /** Téléphone du client (normalisé et affiché). */
  phone?: string | null;
  /** E-mail du client. */
  email?: string | null;
}

const CHANNELS: { key: DeliveryChannel; label: string; icon: typeof Mail }[] = [
  { key: "whatsapp", label: "WhatsApp", icon: MessageCircle },
  { key: "email", label: "E-mail", icon: Mail },
];

export function SendDocumentDialog({
  open,
  onClose,
  documentId,
  reference,
  docType = "invoice",
  onDownload,
  phone,
  email,
}: SendDocumentDialogProps) {
  const { data: status, isLoading } = useNotificationStatus();
  const sendInvoice = useSendInvoice();
  const sendQuote = useSendQuote();
  const sending = docType === "quote" ? sendQuote : sendInvoice;

  const [channel, setChannel] = useState<DeliveryChannel>("whatsapp");
  const [message, setMessage] = useState("");
  const [result, setResult] = useState<SendResult | null>(null);

  // Remise à zéro à chaque ouverture
  useEffect(() => {
    if (open) {
      setResult(null);
      setMessage("");
      setChannel("whatsapp");
    }
  }, [open]);

  const normalizedPhone = useMemo(() => normalizePhone(phone), [phone]);
  const displayPhone = formatPhoneDisplay(normalizedPhone.value ?? phone ?? null);

  const whatsappReady = Boolean(status?.whatsapp.configured);
  const emailReady = Boolean(status?.email.configured);
  const channelReady = channel === "whatsapp" ? whatsappReady : emailReady;
  const configured = isLoading ? undefined : status;

  const handleSend = async () => {
    setResult(null);
    try {
      const res =
        docType === "quote"
          ? await sendQuote.mutateAsync({ quoteId: documentId, channel, message })
          : await sendInvoice.mutateAsync({ invoiceId: documentId, channel, message });
      setResult(res);
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data
        ?.detail;
      setResult({
        mode: "manual",
        channel,
        reason: "error",
        message: typeof detail === "string" ? detail : "Erreur lors de l'envoi.",
        recipient: null,
        whatsapp_mode: null,
        template: null,
        delivery: null,
        pdf_url: "",
      });
    }
  };

  const download = () => onDownload();

  return (
    <Dialog open={open} onOpenChange={(value) => !value && onClose()}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle>Envoyer {reference}</DialogTitle>
          <DialogDescription>
            Choisissez le canal. Le PDF est joint automatiquement.
          </DialogDescription>
        </DialogHeader>

        {/* Sélecteur de canal */}
        <div className="flex gap-2">
          {CHANNELS.map(({ key, label, icon: Icon }) => (
            <button
              key={key}
              type="button"
              onClick={() => {
                setChannel(key);
                setResult(null);
              }}
              className={cn(
                "flex flex-1 items-center justify-center gap-2 rounded-control border px-3 py-2 text-body",
                channel === key
                  ? "border-primary bg-primary/5 font-medium text-primary"
                  : "border-line text-muted hover:bg-subtle",
              )}
            >
              <Icon className="h-4 w-4" />
              {label}
            </button>
          ))}
        </div>

        {/* Contenu du canal WhatsApp */}
        {channel === "whatsapp" && (
          <div className="space-y-3">
            <p className="text-body text-muted">
              Numéro :{" "}
              <span className="font-medium text-ink">{displayPhone || "non renseigné"}</span>
            </p>
            {normalizedPhone.error && displayPhone && (
              <Notice>{normalizedPhone.error} — corrigez le numéro dans la fiche client.</Notice>
            )}
            {configured && !whatsappReady && (
              <Notice>
                WhatsApp n&apos;est pas encore configuré. Téléchargez le PDF et envoyez-le
                depuis WhatsApp ; la connexion se règle dans les paramètres de
                l&apos;application.
              </Notice>
            )}
            {configured && whatsappReady && (
              <>
                <textarea aria-label="Message (facultatif) — un texte par défaut est utilisé sinon"
                  value={message}
                  onChange={(e) => setMessage(e.target.value)}
                  rows={3}
                  placeholder="Message (facultatif) — un texte par défaut est utilisé sinon."
                  className="w-full rounded-control border border-line bg-surface px-3 py-2 text-body"
                />
                <p className="text-small text-faint">
                  Le backend choisit entre message libre (fenêtre 24 h ouverte) et modèle
                  approuvé (fenêtre fermée).
                </p>
              </>
            )}
          </div>
        )}
        {/* Contenu du canal e-mail */}
        {channel === "email" && (
          <div className="space-y-3">
            <p className="text-body text-muted">
              Destinataire :{" "}
              <span className="font-medium text-ink">{email || "non renseigné"}</span>
            </p>
            {configured && !emailReady && (
              <Notice>
                L&apos;envoi d&apos;e-mails n&apos;est pas encore configuré. Téléchargez le
                PDF et envoyez-le depuis votre messagerie.
              </Notice>
            )}
            {configured && emailReady && (
              <textarea aria-label="Message (facultatif)"
                value={message}
                onChange={(e) => setMessage(e.target.value)}
                rows={3}
                placeholder="Message (facultatif)."
                className="w-full rounded-control border border-line bg-surface px-3 py-2 text-body"
              />
            )}
          </div>
        )}

        {/* Résultat de l'envoi */}
        {result && (
          <div
            className={cn(
              "rounded-control p-3 text-body",
              result.mode === "send" ? "bg-success-soft text-success" : "bg-warning-soft text-warning",
            )}
          >
            {result.mode === "send" ? (
              <p>
                Envoyé via {result.channel === "whatsapp" ? "WhatsApp" : "e-mail"} — statut :{" "}
                <strong>{result.delivery?.status ?? "envoyé"}</strong>
                {result.delivery?.recipient ? ` (${result.delivery.recipient})` : ""}
              </p>
            ) : (
              <p>{result.message}</p>
            )}
          </div>
        )}

        <DialogFooter className="gap-2">
          <Button variant="outline" size="sm" onClick={download}>
            <Download className="mr-2 h-4 w-4" />
            Télécharger le PDF
          </Button>
          <Button
            size="sm"
            onClick={handleSend}
            disabled={!configured || !channelReady || sending.isPending}
          >
            {sending.isPending ? (
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            ) : (
              <Send className="mr-2 h-4 w-4" />
            )}
            Envoyer
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function Notice({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex items-start gap-2 rounded-control bg-warning-soft p-3 text-body text-warning">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
      <span>{children}</span>
    </div>
  );
}
