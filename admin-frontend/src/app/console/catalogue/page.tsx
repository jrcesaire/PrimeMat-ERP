/**
 * Console — catalogue par établissement.
 *
 * Un site à la fois : le sélecteur borne tout l'écran, et chaque bascule
 * n'affecte que ce site. Le défaut est « tout est vendable » : l'écran sert donc
 * à **retirer** des exceptions, pas à cocher un catalogue entier — il le dit, et
 * affiche combien de produits sont retirés pour le site courant.
 */
"use client";

import { Suspense, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";

import { AvailabilityTable } from "@/components/catalogue/availability-table";
import { BulkBar } from "@/components/catalogue/bulk-bar";
import { PageHeader } from "@/components/console/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { ErrorAlert } from "@/components/ui/error-alert";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { LoadingBlock } from "@/components/ui/skeleton";
import { useAgenciesAdmin } from "@/hooks/useAgenciesAdmin";
import {
  useAvailabilityPage,
  useAvailabilitySummary,
  useBulkAvailability,
  useProductCategories,
  useSetAvailability,
} from "@/hooks/useAvailability";
import { sortAgencies } from "@/lib/agencies";
import { handleApiError } from "@/lib/api/client";
import { formatCount } from "@/lib/format";
import type { AvailabilityResult } from "@/lib/types";

const PAGE_SIZE = 50;

function statusFromUrl(value: string | null): "" | "enabled" | "disabled" {
  return value === "disabled" || value === "enabled" ? value : "";
}

function CatalogueScreen() {
  const searchParams = useSearchParams();
  const agencies = useAgenciesAdmin();
  const [agencyId, setAgencyId] = useState<number | null>(null);
  const [query, setQuery] = useState("");
  // Le filtre peut venir de l'URL (`?statut=disabled`) : c'est ainsi que
  // l'indicateur « produits retirés » de l'accueil mène à la bonne liste.
  const [status, setStatus] = useState<"" | "enabled" | "disabled">(() =>
    statusFromUrl(searchParams.get("statut")),
  );
  const [page, setPage] = useState(0);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [report, setReport] = useState<{
    result: AvailabilityResult;
    isActive: boolean;
  } | null>(null);

  const activeAgencies = useMemo(
    () => sortAgencies(agencies.data ?? []).filter((agency) => !agency.is_archived),
    [agencies.data],
  );

  useEffect(() => {
    if (agencyId === null && activeAgencies.length > 0) {
      setAgencyId(activeAgencies[0].id);
    }
  }, [agencyId, activeAgencies]);

  const availability = useAvailabilityPage(agencyId, { q: query, status, page });
  const summary = useAvailabilitySummary();
  const categories = useProductCategories();
  const toggle = useSetAvailability(agencyId ?? 0);
  const bulk = useBulkAvailability(agencyId ?? 0);

  const items = availability.data?.items ?? [];
  const total = availability.data?.total ?? 0;
  const disabledTotal = availability.data?.disabled_total ?? 0;
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  const resetView = () => {
    setSelected(new Set());
    setReport(null);
    setPage(0);
  };

  const failure =
    (availability.isError && availability.error) ||
    (toggle.isError && toggle.error) ||
    (bulk.isError && bulk.error) ||
    null;

  return (
    <>
      <PageHeader
        title="Catalogue par site"
        description="Ce que chaque établissement peut vendre. Par défaut, tout est disponible : vous retirez ici ce qu'un site ne doit pas proposer."
        meta={
          availability.data
            ? `${formatCount(total)} produit(s) affiché(s) · ${formatCount(disabledTotal)} retiré(s) sur ce site`
            : undefined
        }
      />

      <Card className="mb-4">
        <CardHeader>
          <CardTitle>Établissement</CardTitle>
        </CardHeader>
        <div className="grid gap-3 sm:grid-cols-3">
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="availability-agency">Site administration</Label>
            <select
              id="availability-agency"
              className="h-10 rounded-control border border-line bg-surface px-3 text-body text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]"
              value={agencyId ?? ""}
              onChange={(event) => {
                setAgencyId(Number(event.target.value));
                resetView();
              }}
            >
              {activeAgencies.map((agency) => (
                <option key={agency.id} value={agency.id}>
                  {agency.short_code ? `${agency.short_code} · ` : ""}
                  {agency.name}
                </option>
              ))}
            </select>
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="availability-search">Rechercher</Label>
            <Input
              id="availability-search"
              placeholder="Nom ou référence"
              value={query}
              onChange={(event) => {
                setQuery(event.target.value);
                resetView();
              }}
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="availability-status">Filtrer</Label>
            <select
              id="availability-status"
              className="h-10 rounded-control border border-line bg-surface px-3 text-body text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]"
              value={status}
              onChange={(event) => {
                setStatus(event.target.value as "" | "enabled" | "disabled");
                resetView();
              }}
            >
              <option value="">Tout</option>
              <option value="enabled">Disponibles sur ce site</option>
              <option value="disabled">Retirés de ce site</option>
            </select>
          </div>
        </div>
        {summary.data && (
          <p className="mt-3 text-small text-muted">
            {formatCount(summary.data.total_disabled)} retrait(s) au total sur{" "}
            {formatCount(summary.data.agencies_affected)} site(s), pour{" "}
            {formatCount(summary.data.products_total)} produit(s) au catalogue.
          </p>
        )}
      </Card>

      {failure && (
        <ErrorAlert
          message={handleApiError(failure).message}
          onRetry={() => void availability.refetch()}
        />
      )}

      {activeAgencies.length === 0 ? (
        <p className="rounded-card border border-line bg-surface p-6 text-body text-muted">
          Aucun établissement actif : créez un site avant de régler son catalogue.
        </p>
      ) : availability.isLoading ? (
        <LoadingBlock label="Chargement du catalogue du site…" />
      ) : items.length === 0 ? (
        <p className="rounded-card border border-line bg-surface p-6 text-body text-muted">
          Aucun produit ne correspond à ce filtre.
        </p>
      ) : (
        <>
          <AvailabilityTable
            items={items}
            selected={selected}
            busyId={toggle.isPending ? (toggle.variables?.productId ?? null) : null}
            onSelect={(productId, checked) =>
              setSelected((current) => {
                const next = new Set(current);
                if (checked) next.add(productId);
                else next.delete(productId);
                return next;
              })
            }
            onToggle={(productId, isActive) =>
              toggle.mutate({ productId, isActive })
            }
          />

          <div className="mt-3 flex items-center justify-between gap-2">
            <p className="text-small text-muted">
              Page {page + 1} sur {pages}
            </p>
            <div className="flex gap-2">
              <Button
                variant="secondary"
                size="sm"
                disabled={page === 0}
                onClick={() => setPage((current) => Math.max(0, current - 1))}
              >
                Précédent
              </Button>
              <Button
                variant="secondary"
                size="sm"
                disabled={page + 1 >= pages}
                onClick={() => setPage((current) => current + 1)}
              >
                Suivant
              </Button>
            </div>
          </div>

          <div className="mt-4">
            <BulkBar
              categories={categories.data ?? []}
              selectedIds={[...selected]}
              pending={bulk.isPending}
              report={report}
              onRun={(payload) =>
                bulk.mutate(payload, {
                  onSuccess: (result) => {
                    setReport({ result, isActive: payload.isActive });
                    setSelected(new Set());
                  },
                })
              }
            />
          </div>
        </>
      )}
    </>
  );
}

/** `useSearchParams` impose une frontière Suspense en rendu statique. */
export default function CataloguePage() {
  return (
    <Suspense
      fallback={<LoadingBlock label="Chargement du catalogue du site…" />}
    >
      <CatalogueScreen />
    </Suspense>
  );
}
