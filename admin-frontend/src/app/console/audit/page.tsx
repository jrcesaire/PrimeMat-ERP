/**
 * Console — journal d'administration.
 *
 * L'écran répond à une seule question : **qui a changé quoi, quand, et depuis
 * quelle adresse**. Trois partis pris :
 *
 * - la liste des actions proposées vient des **données** (`/audit/actions`), pas
 *   d'une constante : une action nouvelle apparaît sans redéploiement, une
 *   action disparue ne traîne pas ;
 * - la période est envoyée avec une fin **inclusive** (le lendemain minuit en
 *   borne exclusive) — sinon les entrées du dernier jour seraient tronquées ;
 * - le total affiché est celui du **filtre**, pas celui de la table : c'est lui
 *   qui donne un sens à la pagination.
 */
"use client";

import { useMemo, useState } from "react";

import { PageHeader } from "@/components/console/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { ErrorAlert } from "@/components/ui/error-alert";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { LoadingBlock } from "@/components/ui/skeleton";
import { useAudit, useAuditActions } from "@/hooks/useAdmin";
import {
  buildAuditParams,
  describeAction,
  periodError,
  type AuditFilters,
} from "@/lib/audit";
import { handleApiError } from "@/lib/api/client";
import { formatCount, formatDateTime, formatRelative } from "@/lib/format";

const ENTITY_TYPES = [
  { value: "", label: "Toutes les entités" },
  { value: "user", label: "Comptes" },
  { value: "role", label: "Rôles" },
  { value: "agency", label: "Établissements" },
];

const EMPTY: AuditFilters = {
  action: "",
  actor: "",
  entityType: "",
  from: "",
  to: "",
  page: 1,
};

const HEAD = "px-3 py-2.5 text-micro font-semibold uppercase tracking-wide text-faint";

export default function AuditPage() {
  const [filters, setFilters] = useState<AuditFilters>(EMPTY);
  const { data, isLoading, isError, error, refetch, isFetching } = useAudit(filters);
  const actions = useAuditActions();

  const error400 = periodError(filters.from, filters.to);
  const params = useMemo(() => buildAuditParams(filters), [filters]);
  const filtered = Object.keys(params).length > 2;
  const items = data?.items ?? [];

  const set = <K extends keyof AuditFilters>(key: K, value: AuditFilters[K]) =>
    setFilters((current) => ({ ...current, [key]: value, page: 1 }));

  return (
    <>
      <PageHeader
        title="Journal"
        description="Qui a changé quoi, quand et depuis quelle adresse. Les entrées sont immuables."
        meta={
          data
            ? `${formatCount(data.total)} entrée(s)${filtered ? " pour ce filtre" : ""}`
            : undefined
        }
        actions={
          filtered ? (
            <Button variant="secondary" onClick={() => setFilters(EMPTY)}>
              Réinitialiser les filtres
            </Button>
          ) : undefined
        }
      />

      <Card className="mb-4">
        <CardHeader>
          <CardTitle>Filtres</CardTitle>
          <span className="text-small text-faint">
            {isFetching ? "Actualisation…" : ""}
          </span>
        </CardHeader>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="audit-action">Action</Label>
            <select
              id="audit-action"
              className="h-10 rounded-control border border-line bg-surface px-3 text-body text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]"
              value={filters.action}
              onChange={(event) => set("action", event.target.value)}
            >
              <option value="">Toutes les actions</option>
              {(actions.data ?? []).map((item) => (
                <option key={item.action} value={item.action}>
                  {describeAction(item.action)} ({item.count})
                </option>
              ))}
            </select>
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="audit-actor">Auteur</Label>
            <Input
              id="audit-actor"
              placeholder="E-mail ou identifiant"
              value={filters.actor}
              onChange={(event) => set("actor", event.target.value)}
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="audit-entity">Entité</Label>
            <select
              id="audit-entity"
              className="h-10 rounded-control border border-line bg-surface px-3 text-body text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]"
              value={filters.entityType}
              onChange={(event) => set("entityType", event.target.value)}
            >
              {ENTITY_TYPES.map((item) => (
                <option key={item.value} value={item.value}>
                  {item.label}
                </option>
              ))}
            </select>
          </div>
          <div className="grid grid-cols-2 gap-2">
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="audit-from">Du</Label>
              <Input
                id="audit-from"
                type="date"
                value={filters.from}
                onChange={(event) => set("from", event.target.value)}
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="audit-to">Au</Label>
              <Input
                id="audit-to"
                type="date"
                value={filters.to}
                onChange={(event) => set("to", event.target.value)}
              />
            </div>
          </div>
        </div>
        <div aria-live="polite" className="mt-2 min-h-[20px]">
          {error400 && <p className="text-body text-danger">{error400}</p>}
        </div>
      </Card>

      {isError ? (
        <ErrorAlert
          message={handleApiError(error).message}
          onRetry={() => void refetch()}
        />
      ) : isLoading ? (
        <LoadingBlock label="Chargement du journal…" />
      ) : items.length === 0 ? (
        <p className="rounded-card border border-line bg-surface p-6 text-body text-muted">
          Aucune entrée ne correspond à ces filtres.
        </p>
      ) : (
        <>
          <div className="relative overflow-x-auto rounded-card border border-line bg-surface">
            <table className="w-full border-collapse text-left">
              <caption className="sr-only">
                Journal d&apos;administration, de la plus récente à la plus ancienne
              </caption>
              <thead>
                <tr className="border-b border-line">
                  <th scope="col" className={HEAD}>
                    Quand
                  </th>
                  <th scope="col" className={HEAD}>
                    Action
                  </th>
                  <th scope="col" className={HEAD}>
                    Auteur
                  </th>
                  <th scope="col" className={HEAD}>
                    Entité
                  </th>
                  <th scope="col" className={HEAD}>
                    Adresse
                  </th>
                </tr>
              </thead>
              <tbody>
                {items.map((entry) => (
                  <tr
                    key={entry.id}
                    className="border-b border-line last:border-0 hover:bg-subtle"
                  >
                    <td className="px-3 py-2.5">
                      <span className="block text-body text-ink">
                        {formatDateTime(entry.created_at)}
                      </span>
                      <span className="block text-small text-faint">
                        {formatRelative(entry.created_at)}
                      </span>
                    </td>
                    <td className="px-3 py-2.5">
                      <span className="block text-body text-ink">
                        {describeAction(entry.action)}
                      </span>
                      <span className="block tabular-nums text-tiny text-faint">
                        {entry.action}
                      </span>
                    </td>
                    <td className="px-3 py-2.5 text-body text-muted">
                      {entry.user_email ?? "—"}
                    </td>
                    <td className="px-3 py-2.5 text-small text-muted">
                      {entry.entity_type}
                      {entry.entity_id !== null && entry.entity_id !== undefined
                        ? ` #${entry.entity_id}`
                        : ""}
                    </td>
                    <td className="px-3 py-2.5 tabular-nums text-tiny text-faint">
                      {entry.ip_address ?? "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="mt-3 flex items-center justify-between gap-2">
            <p className="text-small text-muted">
              Page {data?.page ?? 1} sur {data?.pages ?? 1} —{" "}
              {formatCount(data?.total ?? 0)} entrée(s)
            </p>
            <div className="flex gap-2">
              <Button
                variant="secondary"
                size="sm"
                disabled={(data?.page ?? 1) <= 1}
                onClick={() =>
                  setFilters((current) => ({
                    ...current,
                    page: Math.max(1, current.page - 1),
                  }))
                }
              >
                Précédent
              </Button>
              <Button
                variant="secondary"
                size="sm"
                disabled={(data?.page ?? 1) >= (data?.pages ?? 1)}
                onClick={() =>
                  setFilters((current) => ({ ...current, page: current.page + 1 }))
                }
              >
                Suivant
              </Button>
            </div>
          </div>
        </>
      )}
    </>
  );
}
