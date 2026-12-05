/**
 * Accueil de la console — la question à laquelle l'écran répond :
 * **« les accès sont-ils justes, et qu'est-ce qui est mal réglé ? »**
 *
 * Disposition : indicateurs en haut, puis « À traiter » (l'action immédiate),
 * puis le journal. Les chiffres viennent du serveur : aucun total n'est
 * additionné ici.
 */
"use client";

import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { ErrorAlert } from "@/components/ui/error-alert";
import { LoadingBlock, Skeleton } from "@/components/ui/skeleton";
import { ActivityFeed } from "@/components/console/activity-feed";
import { AttentionList } from "@/components/console/attention-list";
import { KpiTile } from "@/components/console/kpi-tile";
import { PageHeader } from "@/components/console/page-header";
import { useActivity, useOverview } from "@/hooks/useAdmin";
import { delta, formatDateTime } from "@/lib/format";
import { handleApiError } from "@/lib/api/client";

export default function ConsoleHomePage() {
  const { data, isLoading, isError, error, refetch } = useOverview();
  const activity = useActivity(12);

  if (isLoading) {
    return (
      <>
        <PageHeader title="Vue d'ensemble" />
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          {Array.from({ length: 8 }).map((_, index) => (
            <Skeleton key={index} className="h-[104px]" />
          ))}
        </div>
        <div className="mt-6">
          <LoadingBlock label="Chargement des indicateurs…" />
        </div>
      </>
    );
  }

  if (isError || !data) {
    return (
      <>
        <PageHeader title="Vue d'ensemble" />
        <ErrorAlert
          message={handleApiError(error).message}
          onRetry={() => void refetch()}
        />
      </>
    );
  }

  const { accounts, establishments, sessions, products, attention } = data;
  const createdChange = delta(
    accounts.created_last_30_days,
    accounts.created_previous_30_days,
  );
  const revokedChange = delta(
    sessions.revoked_last_7_days,
    sessions.revoked_previous_7_days,
  );

  return (
    <>
      <PageHeader
        title="Vue d'ensemble"
        description="Comptes, établissements et anomalies. Chaque indicateur mène à la liste correspondante."
        meta={`Calculé le ${formatDateTime(data.generated_at)}`}
      />

      <section aria-label="Indicateurs" className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiTile
          label="Comptes actifs"
          value={accounts.active}
          hint={`sur ${accounts.total}`}
          href="/console/utilisateurs?statut=actif"
          title="Comptes autorisés à se connecter, rapportés au nombre total de comptes."
        />
        <KpiTile
          label="Comptes suspendus"
          value={accounts.suspended}
          hint={`sur ${accounts.total}`}
          tone={accounts.suspended > 0 ? "attention" : "neutral"}
          href="/console/utilisateurs?statut=suspendu"
          title="Accès révoqués ou comptes désactivés."
        />
        <KpiTile
          label="Sans rôle"
          value={accounts.without_role}
          hint={`sur ${accounts.total}`}
          tone={accounts.without_role > 0 ? "attention" : "neutral"}
          href="/console/utilisateurs?sans_role=1"
          title="Un compte sans rôle n'ouvre aucun écran : il peut se connecter sans rien voir."
        />
        <KpiTile
          label="Créés sur 30 jours"
          value={accounts.created_last_30_days}
          change={createdChange}
          href="/console/utilisateurs?periode=30j"
          title="Nouveaux comptes sur les 30 derniers jours, comparés aux 30 jours précédents."
        />
        <KpiTile
          label="Révocations sur 7 jours"
          value={sessions.revoked_last_7_days}
          change={revokedChange}
          href="/console/audit?action=user.revoke"
          title="Accès coupés sur les 7 derniers jours, comparés aux 7 jours précédents."
        />
        <KpiTile
          label="Établissements actifs"
          value={establishments.active}
          hint={`sur ${establishments.total}`}
          href="/console/etablissements"
          title="Sites proposés à la connexion. Les établissements archivés sont exclus."
        />
        <KpiTile
          label="Établissements archivés"
          value={establishments.archived}
          hint={`sur ${establishments.total}`}
          tone={establishments.archived > 0 ? "attention" : "neutral"}
          href="/console/etablissements"
          title="Sites fermés sans perte d'historique : ils ne sont plus proposés à la connexion et restent restaurables."
        />
        {products && (
          <KpiTile
            label="Produits retirés"
            value={products.disabled}
            hint={`sur ${products.catalogue_total} produits`}
            tone={products.disabled > 0 ? "attention" : "neutral"}
            href="/console/catalogue?statut=disabled"
            title="Couples (produit, établissement) retirés de la vente. Chaque retrait ne concerne qu'un site."
          />
        )}
      </section>

      <div className="mt-6 grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>À traiter</CardTitle>
            <span className="text-small text-faint tabular">
              {attention.length === 0 ? "—" : `${attention.length} point(s)`}
            </span>
          </CardHeader>
          <AttentionList items={attention} />
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Dernières actions</CardTitle>
            <span className="text-small text-faint">
              {activity.isFetching ? "Actualisation…" : ""}
            </span>
          </CardHeader>
          {activity.isLoading ? (
            <LoadingBlock label="Chargement du journal…" />
          ) : activity.isError ? (
            <ErrorAlert
              message={handleApiError(activity.error).message}
              onRetry={() => void activity.refetch()}
            />
          ) : (
            <ActivityFeed items={activity.data ?? []} />
          )}
        </Card>
      </div>
    </>
  );
}
