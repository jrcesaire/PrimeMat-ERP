/**
 * Paramètres — Apparence : affichage et image d'arrière-plan.
 */
import { AppearanceSettings } from "@/components/settings/appearance-settings";
import { SettingsSectionHeader } from "@/components/settings/settings-section-header";

export default function SettingsAppearancePage() {
  return (
    <div className="space-y-6">
      <SettingsSectionHeader
        title="Apparence"
        description="Affichage de l'application et image d'arrière-plan"
      />
      <AppearanceSettings />
    </div>
  );
}
