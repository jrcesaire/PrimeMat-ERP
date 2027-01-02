/**
 * Paramètres — Postes relais : l'ERP des succursales sans internet.
 */
import { RelaysScreen } from "@/components/settings/relays/relays-screen";
import { SettingsSectionHeader } from "@/components/settings/settings-section-header";

export default function SettingsRelaysPage() {
  return (
    <div className="space-y-6">
      <SettingsSectionHeader
        title="Postes relais"
        description="Un poste par succursale, qui continue de travailler quand internet est coupé"
      />
      <RelaysScreen />
    </div>
  );
}
