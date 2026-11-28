/**
 * État des canaux de diffusion documentaire (lot L3).
 *
 * Carte **de diagnostic** : elle dit ce qui est réellement configuré et ce
 * qu'il faut renseigner sinon. Les secrets (mot de passe SMTP, jeton Meta)
 * restent en variables d'environnement — ils ne sont donc jamais affichés ni
 * modifiables depuis le navigateur.
 */
"use client";

import { AlertTriangle, CheckCircle2, Mail, MessageCircle } from "lucide-react";

import { Card } from "@/components/ui/card";
import { useNotificationStatus } from "@/hooks/useDocumentDelivery";
import { cn } from "@/lib/utils";

function Badge({ ok }: { ok: boolean }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-chip px-2 py-0.5 text-tiny font-medium",
        ok ? "bg-success-soft text-success" : "bg-warning-soft text-warning",
      )}
    >
      {ok ? <CheckCircle2 className="h-3 w-3" /> : <AlertTriangle className="h-3 w-3" />}
      {ok ? "Configuré" : "Non configuré"}
    </span>
  );
}

export function ChannelStatusCard() {
  const { data: status, isLoading } = useNotificationStatus();

  return (
    <Card className="space-y-4 p-4">
      <div>
        <h2 className="font-semibold text-ink">Diffusion des documents</h2>
        <p className="text-small text-muted">
          Canaux utilisés pour envoyer devis, factures et reçus. Sans configuration,
          l&apos;ERP propose le téléchargement du PDF et l&apos;envoi manuel.
        </p>
      </div>

      {isLoading || !status ? (
        <p className="text-body text-muted">Chargement…</p>
      ) : (
        <div className="space-y-3">
          {/* WhatsApp */}
          <div className="flex flex-wrap items-start justify-between gap-2 border-b border-line pb-3">
            <div className="space-y-1">
              <p className="flex items-center gap-2 text-body font-medium text-ink">
                <MessageCircle className="h-4 w-4 text-primary" />
                WhatsApp
              </p>
              <p className="text-small text-muted">
                Mode : <strong>{status.whatsapp.mode}</strong>
                {status.whatsapp.template_invoice
                  ? ` · modèle : ${status.whatsapp.template_invoice} (${status.whatsapp.template_lang})`
                  : " · aucun modèle de facture défini"}
                {` · fenêtre ${status.whatsapp.window_hours} h`}
              </p>
              {!status.whatsapp.configured && (
                <p className="text-small text-faint">
                  À renseigner : <code>WHATSAPP_MODE=cloud</code>, <code>WA_PHONE_NUMBER_ID</code>,{" "}
                  <code>WA_ACCESS_TOKEN</code>, <code>WA_TEMPLATE_INVOICE</code>.
                </p>
              )}
            </div>
            <Badge ok={status.whatsapp.configured} />
          </div>

          {/* E-mail */}
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div className="space-y-1">
              <p className="flex items-center gap-2 text-body font-medium text-ink">
                <Mail className="h-4 w-4 text-primary" />
                E-mail
              </p>
              <p className="text-small text-muted">
                Expéditeur : <strong>{status.email.from ?? "non défini"}</strong>
                {status.email.dry_run ? " · mode simulation (aucun envoi réel)" : ""}
              </p>
              {!status.email.configured && (
                <p className="text-small text-faint">
                  À renseigner : <code>EMAIL_ENABLED=true</code>, <code>SMTP_HOST</code>,{" "}
                  <code>SMTP_FROM</code>, <code>SMTP_USER</code>, <code>SMTP_PASSWORD</code>.
                </p>
              )}
            </div>
            <Badge ok={status.email.configured} />
          </div>
        </div>
      )}

      <p className="rounded-control bg-subtle p-2 text-small text-muted">
        Les identifiants sensibles ne sont volontairement pas modifiables ici : ils vivent
        dans les variables d&apos;environnement du serveur (<code>backend/.env</code>).
        Toute opération d&apos;envoi est journalisée dans <code>document_deliveries</code>.
      </p>
    </Card>
  );
}
