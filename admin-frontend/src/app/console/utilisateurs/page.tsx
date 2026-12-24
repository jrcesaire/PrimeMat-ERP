/**
 * Console — liste des comptes.
 *
 * La liste est **pilotée par l'URL** : recherche, filtres, pagination. Un lien
 * comme `/console/utilisateurs?sans_role=1` (celui de l'accueil) ouvre donc
 * exactement la liste attendue, et le bouton « retour » restaure l'état précédent.
 */
"use client";

import { Suspense } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ChevronLeft, ChevronRight, Users } from "lucide-react";

import { PageHeader } from "@/components/console/page-header";
import { ErrorAlert } from "@/components/ui/error-alert";
import { LoadingBlock } from "@/components/ui/skeleton";
import { NewUserDialog } from "@/components/users/new-user-dialog";
import { UserFilters } from "@/components/users/user-filters";
import { UserTable } from "@/components/users/user-table";
import { useNewForm } from "@/hooks/useNewForm";
import { useAgenciesList, useRolesList, useUsersAdmin } from "@/hooks/useUsersAdmin";
import { handleApiError } from "@/lib/api/client";
import { formatCount } from "@/lib/format";
import {
  EMPTY_FILTERS,
  buildUserHref,
  hasActiveFilters,
  pageCount,
  parseUserFilters,
} from "@/lib/users";

const paginationLink = (enabled: boolean) =>
  enabled
    ? "inline-flex h-8 items-center gap-1 rounded-control border border-line bg-surface px-3 text-body text-ink hover:bg-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]"
    : "pointer-events-none inline-flex h-8 items-center gap-1 rounded-control border border-line px-3 text-body text-ghost";

function UsersScreen() {
  const searchParams = useSearchParams();
  const filters = parseUserFilters(searchParams);

  const { data, isLoading, isFetching, isError, error, refetch } =
    useUsersAdmin(filters);
  const roles = useRolesList();
  const agencies = useAgenciesList();
  const newForm = useNewForm("/console/utilisateurs");

  const total = data?.total ?? 0;
  const pages = pageCount(total);

  return (
    <>
      <PageHeader
        title="Utilisateurs"
        description="Qui a accès, à quoi, et depuis quand. Chaque action est journalisée."
        meta={
          data
            ? `${formatCount(total)} compte(s)${isFetching ? " · actualisation…" : ""}`
            : undefined
        }
      />

      <UserFilters
        filters={filters}
        roles={roles.data ?? []}
        agencies={agencies.data ?? []}
        onCreate={newForm.show}
      />

      {isError ? (
        <ErrorAlert
          message={handleApiError(error).message}
          onRetry={() => void refetch()}
        />
      ) : isLoading ? (
        <LoadingBlock label="Chargement des comptes…" />
      ) : !data || data.items.length === 0 ? (
        <div className="rounded-card border border-line bg-surface px-4 py-10 text-center">
          <Users className="mx-auto h-5 w-5 text-faint" aria-hidden="true" />
          <p className="mt-2 text-body text-ink">
            {hasActiveFilters(filters)
              ? "Aucun compte ne correspond à ces filtres."
              : "Aucun compte. Créez le premier accès."}
          </p>
          <p className="mt-1 text-small text-muted">
            {hasActiveFilters(filters) ? (
              <Link
                href={buildUserHref(EMPTY_FILTERS)}
                className="text-primary hover:underline"
              >
                Effacer les filtres
              </Link>
            ) : (
              "Le bouton « Nouveau compte » génère un mot de passe provisoire."
            )}
          </p>
        </div>
      ) : (
        <>
          <UserTable users={data.items} />

          <nav
            aria-label="Pagination des comptes"
            className="mt-3 flex items-center justify-between gap-3"
          >
            <p className="text-small text-faint tabular">
              Page {filters.page} sur {pages} · {formatCount(total)} compte(s)
            </p>
            <div className="flex items-center gap-2">
              <Link
                href={buildUserHref(filters, { page: Math.max(1, filters.page - 1) })}
                aria-disabled={filters.page <= 1}
                className={paginationLink(filters.page > 1)}
              >
                <ChevronLeft className="h-4 w-4" aria-hidden="true" />
                Précédent
              </Link>
              <Link
                href={buildUserHref(filters, { page: Math.min(pages, filters.page + 1) })}
                aria-disabled={filters.page >= pages}
                className={paginationLink(filters.page < pages)}
              >
                Suivant
                <ChevronRight className="h-4 w-4" aria-hidden="true" />
              </Link>
            </div>
          </nav>
        </>
      )}

      {newForm.open && <NewUserDialog onClose={newForm.close} />}
    </>
  );
}

export default function UsersPage() {
  return (
    <Suspense fallback={<LoadingBlock label="Chargement…" />}>
      <UsersScreen />
    </Suspense>
  );
}
