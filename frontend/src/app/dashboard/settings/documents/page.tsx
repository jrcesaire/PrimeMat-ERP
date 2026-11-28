/**
 * Paramètres — section « Documents » (nomenclature des pièces, filigrane, CGV)
 * et état des canaux de diffusion (WhatsApp / e-mail).
 */
import { SettingsScreen } from "@/components/settings/settings-screen";
import { ChannelStatusCard } from "@/components/settings/channel-status-card";

export default function SettingsDocumentsPage() {
  return (
    <div className="space-y-6">
      <SettingsScreen section="documents" />
      <ChannelStatusCard />
    </div>
  );
}
