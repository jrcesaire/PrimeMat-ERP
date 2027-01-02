/**
 * Paramètres — Corrections : dernier recours du superadministrateur.
 */
import { Suspense } from "react";
import { CorrectionsScreen } from "@/components/settings/corrections/corrections-screen";
import { SettingsSectionHeader } from "@/components/settings/settings-section-header";

export default function SettingsCorrectionsPage() {
  return (
    <div className="space-y-6">
      <SettingsSectionHeader
        title="Corrections"
        description="Supprimer, rouvrir ou modifier n'importe quelle pièce, dans tous les établissements"
      />
      <Suspense>
        <CorrectionsScreen />
      </Suspense>
    </div>
  );
}
