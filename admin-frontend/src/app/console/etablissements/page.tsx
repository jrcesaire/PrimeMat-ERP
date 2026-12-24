/**
 * Console — liste des établissements.
 *
 * Chaque ligne donne trois choses : où en est le site (siège, ouvert, fermé,
 * archivé), combien de comptes y sont affectés, et ce qu'on peut lui faire.
 * L'archivage n'est jamais une suppression : il se refuse (siège, dernier site
 * actif, pièces rattachées) et se défait.
 */
"use client";

import { Plus } from "lucide-react";

import { AgencyTable } from "@/components/agencies/agency-table";
import { NewAgencyDialog } from "@/components/agencies/new-agency-dialog";
import { PageHeader } from "@/components/console/page-header";
import { Button } from "@/components/ui/button";
import { ErrorAlert } from "@/components/ui/error-alert";
import { LoadingBlock } from "@/components/ui/skeleton";
import {
  useAgenciesAdmin,
  useArchiveAgency,
  useRestoreAgency,
} from "@/hooks/useAgenciesAdmin";
import { useAvailabilitySummary } from "@/hooks/useAvailability";
import { useNewForm } from "@/hooks/useNewForm";
import { activeAgencyCount, sortAgencies } from "@/lib/agencies";
import { handleApiError } from "@/lib/api/client";
import { formatCount } from "@/lib/format";

export default function AgenciesPage() {
  const { data, isLoading, isError, error, refetch } = useAgenciesAdmin();
  const archive = useArchiveAgency();
  const restore = useRestoreAgency();
  const availability = useAvailabilitySummary();
  const newForm = useNewForm("/console/etablissements");

  const agencies = sortAgencies(data ?? []);
  // Compteur fourni par le module catalogue (il possède `product_agencies`) :
  // la liste des sites n'invente pas de chiffre, elle affiche celui du serveur.
  const disabledProducts = availability.data
    ? Object.fromEntries(
        availability.data.items.map((item) => [
          item.agency_id,
          item.disabled_products,
        ]),
      )
    : undefined;
  const active = activeAgencyCount(agencies);
  const archived = agencies.filter((agency) => agency.is_archived).length;
  const busyId = archive.isPending
    ? archive.variables
    : restore.isPending
      ? restore.variables
      : null;
  const failure = archive.error ?? restore.error;

  return (
    <>
      <PageHeader
        title="Établissements"
        description="Quels sites tournent, qui y travaille, et lesquels sont fermés. Un site archivé ne disparaît pas : il quitte la sélection."
        meta={
          data
            ? `${formatCount(agencies.length)} site(s) · ${active} actif(s)`
            : undefined
        }
        actions={
          <Button type="button" onClick={newForm.show}>
            <Plus className="h-4 w-4" aria-hidden="true" />
            Nouvel établissement
          </Button>
        }
      />

      {isError ? (
        <ErrorAlert
          message={handleApiError(error).message}
          onRetry={() => void refetch()}
        />
      ) : isLoading ? (
        <LoadingBlock label="Chargement des établissements…" />
      ) : agencies.length === 0 ? (
        <p className="rounded-card border border-line bg-surface p-6 text-body text-muted">
          Aucun établissement visible. Créez le premier site de l&apos;entreprise.
        </p>
      ) : (
        <>
          <AgencyTable
            agencies={agencies}
            disabledProducts={disabledProducts}
            busyId={busyId}
            onArchive={(id) => archive.mutate(id)}
            onRestore={(id) => restore.mutate(id)}
          />
          {failure && (
            <p aria-live="polite" className="mt-3 text-body text-danger">
              {handleApiError(failure).message}
            </p>
          )}
          {archived > 0 && (
            <p className="mt-3 text-small text-muted">
              {formatCount(archived)} établissement(s) archivé(s) : ils restent
              visibles ici, mais ne sont plus proposés à la connexion.
            </p>
          )}
        </>
      )}

      {newForm.open && <NewAgencyDialog onClose={newForm.close} />}
    </>
  );
}
