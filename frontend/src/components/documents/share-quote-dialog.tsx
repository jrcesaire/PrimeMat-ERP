/**
 * Partage d'un devis avec le client.
 *
 * - lien public : le client lit le devis et le valide en ligne ;
 * - WhatsApp : lien `wa.me`, sans API. Un tel lien ne peut pas joindre de
 *   fichier : le message porte l'adresse du PDF. Là où l'appareil sait
 *   partager un fichier, le PDF lui-même peut aussi partir par WhatsApp ;
 * - e-mail : envoi SMTP, PDF joint et lien de validation dans le message.
 */
"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  Check,
  Copy,
  Download,
  ExternalLink,
  FileUp,
  Mail,
  MessageCircle,
} from "lucide-react";

import { Button, buttonVariants } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm";
import { FormDialog } from "@/components/ui/form-dialog";
import { Input } from "@/components/ui/input";
import { Notice } from "@/components/ui/notice";
import { Textarea } from "@/components/ui/textarea";
import { useNotificationStatus, useSendQuote } from "@/hooks/useDocumentDelivery";
import {
  useCreateQuoteShare,
  useRevokeQuoteShare,
  type QuoteShare,
} from "@/hooks/useQuoteShare";
import { apiClient, handleApiError } from "@/lib/api/client";
import { printQuote } from "@/lib/api/pdf";
import { formatPhoneDisplay, normalizePhone } from "@/lib/phone";
import { publicQuoteUrls, whatsappLink } from "@/lib/quote-share";
import { formatDate } from "@/lib/utils";

interface ShareQuoteDialogProps {
  quoteId: number;
  reference: string;
  amount: number;
  onClose: () => void;
}

/** L'appareil sait-il envoyer un fichier PDF à une autre application ? */
function canSharePdf(): boolean {
  if (typeof navigator === "undefined" || !navigator.canShare) return false;
  return navigator.canShare({
    files: [new File([""], "devis.pdf", { type: "application/pdf" })],
  });
}

export function ShareQuoteDialog({ quoteId, reference, amount, onClose }: ShareQuoteDialogProps) {
  const confirm = useConfirm();
  const { mutate: createLink, ...creation } = useCreateQuoteShare();
  const revoke = useRevokeQuoteShare();
  const [share, setShare] = useState<QuoteShare | null>(null);

  // Ouvrir la fenêtre crée le lien, ou prolonge celui déjà envoyé.
  const requested = useRef(false);
  useEffect(() => {
    if (requested.current) return;
    requested.current = true;
    createLink(quoteId, { onSuccess: setShare });
  }, [createLink, quoteId]);

  const urls = share ? publicQuoteUrls(share, window.location.origin) : null;

  const disableLink = async () => {
    const { confirmed } = await confirm({
      title: "Désactiver ce lien ?",
      description:
        "Le client ne pourra plus ouvrir ni valider le devis avec l'adresse déjà envoyée. Un nouveau partage créera une autre adresse.",
      confirmLabel: "Désactiver le lien",
      tone: "warning",
    });
    if (!confirmed) return;
    revoke.mutate(quoteId, { onSuccess: onClose });
  };

  const failure = creation.error ?? revoke.error;
  return (
    <FormDialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={`Partager le devis ${reference}`}
      description="Le client ouvre le devis sur son téléphone et le valide en ligne."
      error={failure ? handleApiError(failure).message : undefined}
    >
      {creation.isPending && (
        <p role="status" className="text-body text-muted">
          Création du lien…
        </p>
      )}
      {share && urls && (
        <>
          <LinkSection url={urls.page} share={share} />
          <WhatsAppSection
            share={share}
            quoteId={quoteId}
            reference={reference}
            amount={amount}
            urls={urls}
          />
          <EmailSection quoteId={quoteId} email={share.partner_email} />
        </>
      )}
      <div className="flex flex-wrap justify-between gap-2">
        <Button variant="outline" size="sm" onClick={() => void printQuote(quoteId)}>
          <Download className="h-4 w-4" />
          Télécharger le PDF
        </Button>
        {share?.active && (
          <Button
            variant="ghost"
            size="sm"
            className="text-danger"
            disabled={revoke.isPending}
            onClick={() => void disableLink()}
          >
            Désactiver le lien
          </Button>
        )}
      </div>
    </FormDialog>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="space-y-2 rounded-control border border-line p-4">
      <h3 className="text-body font-semibold text-ink">{title}</h3>
      {children}
    </section>
  );
}

function LinkSection({ url, share }: { url: string; share: QuoteShare }) {
  const [copied, setCopied] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
      setTimeout(() => setCopied(false), 2500);
    } catch {
      // Presse-papiers refusé : l'adresse est sélectionnée pour un Ctrl+C.
      inputRef.current?.select();
    }
  };

  return (
    <Section title="Lien du devis">
      <div className="flex flex-wrap gap-2">
        <Input
          ref={inputRef}
          readOnly
          value={url}
          aria-label="Lien public du devis"
          onFocus={(event) => event.target.select()}
          className="min-w-0 flex-1 basis-60"
        />
        <Button variant="outline" onClick={() => void copy()}>
          {copied ? <Check className="h-4 w-4 text-success" /> : <Copy className="h-4 w-4" />}
          <span aria-live="polite">{copied ? "Copié" : "Copier"}</span>
        </Button>
        <a
          href={url}
          target="_blank"
          rel="noreferrer"
          className={buttonVariants({ variant: "outline" })}
        >
          <ExternalLink className="h-4 w-4" />
          Ouvrir
        </a>
      </div>
      <p className="text-small text-muted">
        Valable jusqu&apos;au {formatDate(share.expires_at)}.{" "}
        {share.viewed_at
          ? `Dernière ouverture le ${new Date(share.viewed_at).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" })}.`
          : "Pas encore ouvert."}
      </p>
    </Section>
  );
}

function WhatsAppSection({
  share,
  quoteId,
  reference,
  amount,
  urls,
}: {
  share: QuoteShare;
  quoteId: number;
  reference: string;
  amount: number;
  urls: { page: string; pdf: string };
}) {
  const phone = normalizePhone(share.partner_phone).value;
  // Le partage n'est permis qu'au moment d'un clic, et produire le PDF prend
  // quelques secondes : un premier clic le prépare, le second l'envoie.
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const prepare = async () => {
    setBusy(true);
    setError(null);
    try {
      const { data } = await apiClient.get(`/sales/quotes/${quoteId}/print`, {
        responseType: "blob",
      });
      setFile(new File([data], `Devis - ${reference}.pdf`, { type: "application/pdf" }));
    } catch {
      setError("Le PDF n'a pas pu être préparé. Réessayez.");
    } finally {
      setBusy(false);
    }
  };

  const send = async () => {
    if (!file) return;
    try {
      await navigator.share({ files: [file], title: file.name });
    } catch (err) {
      if ((err as Error).name !== "AbortError") setError("Le partage du fichier a échoué.");
    }
  };

  return (
    <Section title="WhatsApp">
      <p className="text-body text-muted">
        {phone
          ? `Conversation avec ${formatPhoneDisplay(phone)}, message prêt à envoyer avec le lien du devis et celui du PDF.`
          : "Le client n'a pas de numéro valide : vous choisirez la conversation dans WhatsApp."}
      </p>
      <div className="flex flex-wrap gap-2">
        <a
          href={whatsappLink({
            phone,
            partner: share.partner_name,
            reference,
            amount,
            urls,
          })}
          target="_blank"
          rel="noreferrer"
          className={buttonVariants()}
        >
          <MessageCircle className="h-4 w-4" />
          Ouvrir WhatsApp
        </a>
        {canSharePdf() && (
          <Button
            variant="outline"
            loading={busy}
            onClick={() => void (file ? send() : prepare())}
          >
            <FileUp className="h-4 w-4" />
            {file ? "Envoyer le fichier PDF" : "Préparer le fichier PDF"}
          </Button>
        )}
      </div>
      {error && <Notice tone="danger">{error}</Notice>}
    </Section>
  );
}

function EmailSection({ quoteId, email }: { quoteId: number; email: string | null }) {
  const { data: status } = useNotificationStatus();
  const send = useSendQuote();
  const [message, setMessage] = useState("");
  const ready = status?.email.configured ?? false;

  const result = send.data;
  const sent = result?.mode === "send" && result.delivery?.status !== "failed";
  const failure = send.error
    ? handleApiError(send.error).message
    : result && !sent
      ? (result.delivery?.error ?? result.message ?? "L'e-mail n'est pas parti.")
      : null;

  return (
    <Section title="E-mail">
      {status && !ready ? (
        <p className="text-body text-muted">
          L&apos;envoi d&apos;e-mails n&apos;est pas configuré.{" "}
          <Link href="/dashboard/settings/communications" className="text-primary underline">
            Régler l&apos;adresse d&apos;envoi
          </Link>
        </p>
      ) : !email ? (
        <p className="text-body text-muted">
          Le client n&apos;a pas d&apos;adresse e-mail : ajoutez-la dans sa fiche.
        </p>
      ) : (
        <>
          <p className="text-body text-muted">
            À {email}, avec le PDF joint et le lien de validation.
          </p>
          <Textarea
            aria-label="Message de l'e-mail (facultatif)"
            placeholder="Message (facultatif). Sans texte, un message standard est envoyé."
            value={message}
            onChange={(event) => setMessage(event.target.value)}
            rows={3}
          />
          <Button
            variant="outline"
            loading={send.isPending}
            disabled={!ready}
            onClick={() => send.mutate({ quoteId, channel: "email", message })}
          >
            <Mail className="h-4 w-4" />
            Envoyer l&apos;e-mail
          </Button>
        </>
      )}
      {sent && <Notice tone="success">E-mail envoyé à {result?.recipient}.</Notice>}
      {failure && <Notice tone="danger">{failure}</Notice>}
    </Section>
  );
}
