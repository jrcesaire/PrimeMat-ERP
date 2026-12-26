/**
 * Paramètres — Assistant IA : fournisseur en ligne ou modèle local.
 */
import { AiSettingsForm } from "@/components/settings/ai-settings-form";

export default function SettingsAiPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-heading font-semibold leading-tight text-ink">Assistant IA</h1>
        <p className="text-body text-muted">
          Service qui lit les demandes des clients pour préparer les devis : un fournisseur en
          ligne, ou un modèle installé dans l’entreprise.
        </p>
      </div>
      <AiSettingsForm />
    </div>
  );
}
