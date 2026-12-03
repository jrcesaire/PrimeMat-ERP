/**
 * Page du tableau de bord — vue d'ensemble de l'activité.
 *
 * Disposition « GEA ERP » : en-tête, rangée de 4 indicateurs clés, tuile de
 * consolidation, activité commerciale, opérations — et, **à droite**, une
 * colonne flottante (collante) des livraisons prévues. Le padding de la zone
 * principale a été resserré pour lui laisser la place.
 */
"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { LayoutGrid, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/ui/page-header";
import { DashboardKpis } from "@/components/dashboard/DashboardKpis";
import { ConsolidatedRevenue } from "@/components/dashboard/ConsolidatedRevenue";
import { PlannedDeliveries } from "@/components/dashboard/PlannedDeliveries";
import { RevenueChart } from "@/components/dashboard/RevenueChart";
import { SalesChannels } from "@/components/dashboard/SalesChannels";
import { RecentOrders } from "@/components/dashboard/RecentOrders";
import { TodayAlerts } from "@/components/dashboard/TodayAlerts";
import { QuickAccessBar } from "@/components/dashboard/QuickAccessBar";
import { useCurrentUser } from "@/hooks/useAuth";

export default function DashboardPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { data: user } = useCurrentUser();

  // Salutation personnalisée quand le profil est chargé.
  const firstName =
    user?.first_name?.trim() || user?.full_name?.trim().split(" ")[0] || "";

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
          <div className="lg:col-span-2">
            <RecentOrders />
          </div>
          <TodayAlerts />
        </div>

        <QuickAccessBar />
      </div>

      {/* Colonne flottante : livraisons prévues (planifiées à l'encaissement). */}
      <PlannedDeliveries />
    </div>
  );
}
