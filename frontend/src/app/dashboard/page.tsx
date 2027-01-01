/**
 * Page du tableau de bord — vue d'ensemble de l'activité.
 *
 * Disposition « GEA ERP » : en-tête, rangée de 4 indicateurs clés, tuile de
 * consolidation, activité commerciale, opérations — et, **à droite**, une
 * colonne flottante (collante) partagée entre les livraisons prévues et les
 * demandes de devis reçues du site.
 */
"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { LayoutGrid, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/ui/page-header";
import { AtelierDashboard } from "@/components/dashboard/AtelierDashboard";
import { DashboardKpis } from "@/components/dashboard/DashboardKpis";
import { ConsolidatedRevenue } from "@/components/dashboard/ConsolidatedRevenue";
import { PlannedDeliveries } from "@/components/dashboard/PlannedDeliveries";
import { RevenueChart } from "@/components/dashboard/RevenueChart";
import { SalesChannels } from "@/components/dashboard/SalesChannels";
import { RecentOrders } from "@/components/dashboard/RecentOrders";
import { TodayAlerts } from "@/components/dashboard/TodayAlerts";
import { QuickAccessBar } from "@/components/dashboard/QuickAccessBar";
import { WebRequestsTile } from "@/components/dashboard/WebRequestsTile";
import { useDisplay } from "@/components/providers/theme-provider";
import { useCurrentUser, usePermission } from "@/hooks/useAuth";

export default function DashboardPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { data: user } = useCurrentUser();
  const can = usePermission();
  const { display } = useDisplay();
  // En « Brume », les points d'attention rejoignent la colonne de droite.
  const brume = display === "brume";

  // Salutation personnalisée quand le profil est chargé.
  const firstName =
    user?.first_name?.trim() || user?.full_name?.trim().split(" ")[0] || "";

  if (display === "atelier") return <AtelierDashboard firstName={firstName} />;

  return (
    <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1fr)_320px]">
      <div className="min-w-0 space-y-8 pb-12">
        <PageHeader
          eyebrow="Tableau de bord"
          title={firstName ? `Bonjour, ${firstName}` : "Bonjour,"}
          subtitle="Voici ce qui se passe dans votre entreprise aujourd'hui."
          actions={
            <>
              <Button
                variant="outline"
                size="sm"
                onClick={() => router.push("/")}
                title="Retour à toutes les applications"
              >
                <LayoutGrid className="h-4 w-4" />
                Toutes les applications
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={() => queryClient.invalidateQueries()}
                title="Recharger les indicateurs"
              >
                <RefreshCw className="h-4 w-4" />
                Actualiser
              </Button>
            </>
          }
        />

        {/* Indicateurs clés — visibles dès l'ouverture du tableau de bord. */}
        <DashboardKpis />

        {/* Consolidation multi-établissements (D-04) — profils de portée groupe. */}
        <ConsolidatedRevenue />

        {/* Activité commerciale */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <div className="lg:col-span-2">
            <RevenueChart />
          </div>
          <SalesChannels />
        </div>

        {/* Opérations et points d'attention */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <div className={brume ? "lg:col-span-3" : "lg:col-span-2"}>
            <RecentOrders />
          </div>
          {!brume && <TodayAlerts />}
        </div>

        <QuickAccessBar />
      </div>

      {/* Colonne flottante. `self-start` est indispensable : un élément de
          grille est étiré sur toute la rangée, ce qui annule `sticky`. En
          « Brume », la colonne suit simplement la page. */}
      <aside
        className={
          brume
            ? "flex min-w-0 flex-col gap-6"
            : "flex min-w-0 flex-col gap-4 xl:sticky xl:top-4 xl:h-[calc(100vh-8.5rem)] xl:self-start"
        }
      >
        {brume && <TodayAlerts />}
        <PlannedDeliveries className="xl:min-h-0 xl:flex-1" />
        {can("quote:view") && <WebRequestsTile className="xl:min-h-0 xl:flex-1" />}
      </aside>
    </div>
  );
}
