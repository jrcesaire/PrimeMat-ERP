/**
 * Paramètres > Communications — configuration des canaux de diffusion.
 *
 * Les secrets sont éditables ici et enregistrés en base ; le backend les
 * renvoie **masqués** (`••••`). Laisser un champ masqué tel quel ne l'écrase
 * pas : il faut saisir une nouvelle valeur pour le remplacer.
 */
"use client";

import { useEffect, useState } from "react";
import { Mail, MessageCircle, Save } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  useCommunicationSettings,
  useUpdateCommunicationSettings,
  type CommunicationConfig,
} from "@/hooks/useDocumentDelivery";
import { cn } from "@/lib/utils";

type Form = Partial<CommunicationConfig>;

/** Champs en lecture seule (calculés par le backend). */
const READ_ONLY = new Set(["email_configured", "whatsapp_configured"]);

export function CommunicationSettingsForm() {
  const { data, isLoading } = useCommunicationSettings();
  const update = useUpdateCommunicationSettings();

  const [form, setForm] = useState<Form>({});
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (data) setForm(data);
  }, [data]);

  const text = (key: keyof CommunicationConfig) => ({
    value: (form[key] as string | undefined) ?? "",
    onChange: (event: React.ChangeEvent<HTMLInputElement>) =>
      setForm((prev) => ({ ...prev, [key]: event.target.value })),
  });

  const toggle = (key: keyof CommunicationConfig) => ({
    checked: Boolean(form[key]),
    onChange: (event: React.ChangeEvent<HTMLInputElement>) =>
      setForm((prev) => ({ ...prev, [key]: event.target.checked })),
  });

  const save = async () => {
    setError(null);
    const payload: Form = { ...form };
    for (const key of READ_ONLY) delete payload[key as keyof CommunicationConfig];
    try {
      await update.mutateAsync(payload);
      setSaved(true);
      setTimeout(() => setSaved(false), 2500);
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data
        ?.detail;
      setError(typeof detail === "string" ? detail : "Enregistrement impossible.");
    }
  };

  if (isLoading || !data) {
    return <p className="text-body text-muted">Chargement des paramètres…</p>;
  }

  return (
    <div className="space-y-4">
      {/* WhatsApp */}
      <Card className="space-y-4 p-4">
        <div className="flex items-center gap-2">
          <MessageCircle className="h-4 w-4 text-primary" />
          <h2 className="font-semibold text-ink">WhatsApp Cloud API</h2>
          <span
            className={cn(
              "ml-auto rounded-chip px-2 py-0.5 text-tiny font-medium",
              data.whatsapp_configured
                ? "bg-success-soft text-success"
                : "bg-warning-soft text-warning",
            )}
          >
            {data.whatsapp_configured ? "Configuré" : "Non configuré"}
          </span>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Field label="Mode" hint="disabled ou cloud">
            <select aria-label="Mode d'envoi WhatsApp"
              className="w-full rounded-control border border-line bg-surface px-3 py-2 text-body"
              value={(form.whatsapp_mode as string) ?? "disabled"}
              onChange={(event) => setForm((p) => ({ ...p, whatsapp_mode: event.target.value }))}
            >
              <option value="disabled">Désactivé (repli manuel)</option>
              <option value="cloud">Cloud API</option>
            </select>
          </Field>
          <Field label="Identifiant du numéro (phone_number_id)">
            <Input {...text("wa_phone_number_id")} />
          </Field>
          <Field label="Compte WhatsApp Business (WABA ID)">
            <Input {...text("wa_business_account_id")} />
          </Field>
          <Field label="Modèle de facture approuvé">
            <Input {...text("wa_template_invoice")} placeholder="facture_v1" />
          </Field>
          <Field label="Langue du modèle">
            <Input {...text("wa_template_lang")} placeholder="fr" />
          </Field>
          <Field label="Indicatif par défaut">
            <Input {...text("wa_default_country")} placeholder="+225" />
          </Field>
          <Field label="Jeton d'accès Meta" hint="masqué après enregistrement">
            <Input {...text("wa_access_token")} type="password" />
          </Field>
          <Field label="Secret d'application Meta" hint="vérifie la signature du webhook">
            <Input {...text("wa_app_secret")} type="password" />
          </Field>
          <Field label="Jeton de vérification du webhook">
            <Input {...text("wa_verify_token")} />
          </Field>
          <Field label="URL HTTPS publique de l'ERP" hint="base du webhook">
            <Input {...text("public_base_url")} placeholder="https://erp.mondomaine.ci" />
          </Field>
        </div>
      </Card>

      {/* E-mail */}
      <Card className="space-y-4 p-4">
        <div className="flex items-center gap-2">
          <Mail className="h-4 w-4 text-primary" />
          <h2 className="font-semibold text-ink">E-mail (SMTP)</h2>
          <span
            className={cn(
              "ml-auto rounded-chip px-2 py-0.5 text-tiny font-medium",
              data.email_configured
                ? "bg-success-soft text-success"
                : "bg-warning-soft text-warning",
            )}
          >
            {data.email_configured ? "Configuré" : "Non configuré"}
          </span>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Field label="Hôte SMTP">
            <Input {...text("smtp_host")} placeholder="smtp.gmail.com" />
          </Field>
          <Field label="Port">
            <Input {...text("smtp_port")} placeholder="587" />
          </Field>
          <Field label="Expéditeur (adresse)">
            <Input {...text("smtp_from")} placeholder="facturation@mondomaine.ci" />
          </Field>
          <Field label="Nom de l'expéditeur">
            <Input {...text("smtp_from_name")} />
          </Field>
          <Field label="Utilisateur SMTP">
            <Input {...text("smtp_user")} />
          </Field>
          <Field label="Mot de passe SMTP" hint="masqué après enregistrement">
            <Input {...text("smtp_password")} type="password" />
          </Field>
        </div>

        <div className="flex flex-wrap items-center gap-6">
          <label className="flex items-center gap-2 text-body text-ink">
            <input type="checkbox" {...toggle("email_enabled")} />
            Activer l&apos;envoi d&apos;e-mails
          </label>
          <label className="flex items-center gap-2 text-body text-ink">
            <input type="checkbox" {...toggle("smtp_tls")} />
            Connexion TLS (recommandé)
          </label>
        </div>
      </Card>

      {error && <div className="rounded-control bg-danger-soft p-3 text-body text-danger">{error}</div>}

      <div className="flex items-center gap-3">
        <Button onClick={save} disabled={update.isPending}>
          <Save className="mr-2 h-4 w-4" />
          {update.isPending ? "Enregistrement…" : "Enregistrer"}
        </Button>
        {saved && <span className="text-body text-success">Paramètres enregistrés.</span>}
        <span className="ml-auto text-small text-faint">
          URL du webhook à déclarer chez Meta :{" "}
          <code>
            {(form.public_base_url as string) || "https://votre-domaine"}
            /api/v1/webhooks/whatsapp
          </code>
        </span>
      </div>
    </div>
  );
}

function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="space-y-1">
      <Label className="text-small text-muted">{label}</Label>
      {children}
      {hint && <p className="text-tiny text-faint">{hint}</p>}
    </div>
  );
}

