/**
 * Paramètres — Communications : WhatsApp (Cloud API) et e-mail (SMTP).
 *
 * Tout est configurable ici par l'utilisateur (numéro, jetons, webhook,
 * serveur SMTP) : aucun accès au serveur n'est requis pour activer l'envoi.
 */
import { CommunicationSettingsForm } from "@/components/settings/communication-settings-form";
import { ChannelStatusCard } from "@/components/settings/channel-status-card";

export default function SettingsCommunicationsPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-heading font-semibold leading-tight text-ink">Communications</h1>
        <p className="text-body text-muted">
          Envoi des documents par WhatsApp ou e-mail, et réception des accusés de
          réception.
        </p>
      </div>

      <CommunicationSettingsForm />
      <ChannelStatusCard />
    </div>
  );
}