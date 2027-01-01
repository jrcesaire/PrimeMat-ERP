/**
 * Tuile « CA agrégé » du tableau de bord (D-04).
 *
 * Réservée aux profils de portée groupe (`agency:view_all` / `agency:admin_all`
 * / superadmin) et aux entreprises de plusieurs établissements : elle consolide
 * le CA facturé, les encaissements et les dépenses des sites cochés. Les
 * indicateurs du dessus restent, eux, ceux de l'établissement actif.
 */
"use client";

import { useEffect, useMemo, useState } from "react";
import { Building2, Loader2 } from "lucide-react";

import { Card } from "@/components/ui/card";
import { useAgenciesSummary, useReportingAgencies } from "@/hooks/useReporting";
import { cn, formatCurrency, formatNumber } from "@/lib/utils";

export function ConsolidatedRevenue() {
  const { data: scope, isLoading } = useReportingAgencies();
  const agencies = useMemo(() => scope?.agencies ?? [], [scope]);
  const [selected, setSelected] = useState<number[] | null>(null);

  // Tout est coché au départ : la consolidation complète est la vue attendue.
  useEffect(() => {
    if (selected === null && agencies.length > 0) {
      setSelected(agencies.map((agency) => agency.id));
    }
  }, [agencies, selected]);

  const ids = selected ?? [];
  const { data: rows = [], isFetching } = useAgenciesSummary(ids);

  if (isLoading) return null;
  // Mono-site ou profil borné à son établissement : rien à consolider.
  if (!scope?.can_aggregate || agencies.length < 2) return null;

  const total = rows.reduce((sum, row) => sum + Number(row.invoiced ?? 0), 0);
  const allSelected = ids.length === agencies.length;

  const toggle = (id: number) =>
    setSelected((current) => {
      const list = current ?? [];
      return list.includes(id)
        ? list.filter((value) => value !== id)
        : [...list, id];
    });

  return (
    <Card className="p-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="flex items-center gap-2 text-title font-semibold">
            <Building2 className="h-5 w-5 text-info" />
            CA agrégé
          </h2>
          <p className="text-body text-muted">
            Consolidation des établissements cochés — les indicateurs du dessus
            restent ceux de votre établissement actif.
          </p>
        </div>
        <div className="text-right">
          <p className="text-small text-muted">Total facturé</p>
          <p className="text-title font-semibold tabular-nums text-ink">
            {formatCurrency(total)}
          </p>
        </div>
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-4">
        <label className="flex items-center gap-2 text-small text-muted">
          <input
            type="checkbox"
            checked={allSelected}
            onChange={() =>
              setSelected(allSelected ? [] : agencies.map((agency) => agency.id))
            }
            className="h-4 w-4 rounded border-line"
          />
          Tous
        </label>
        {agencies.map((agency) => (
          <label
            key={agency.id}
            className="flex items-center gap-2 text-small text-muted"
          >
            <input
              type="checkbox"
              checked={ids.includes(agency.id)}
              onChange={() => toggle(agency.id)}
              className="h-4 w-4 rounded border-line"
            />
            {agency.name}
            {agency.short_code && (
              <span className="tabular-nums text-tiny text-faint">
                {agency.short_code}
              </span>
            )}
          </label>
        ))}
        {isFetching && <Loader2 className="h-4 w-4 animate-spin text-faint" />}
      </div>

      {ids.length === 0 ? (
        <p className="mt-4 text-body text-muted">
          Sélectionnez au moins un établissement pour afficher la consolidation.
        </p>
      ) : (
        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-body">
            <thead>
              <tr className="border-b border-line text-left text-micro uppercase tracking-[0.06em] text-muted">
                <th className="px-3 py-2">Établissement</th>
                <th className="px-3 py-2 text-right">Factures</th>
                <th className="px-3 py-2 text-right">CA facturé</th>
                <th className="px-3 py-2 text-right">Encaissé</th>
                <th className="px-3 py-2 text-right">Dépenses</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.agency_id} className="border-b border-line">
                  <td className="px-3 py-2 font-medium text-ink">
                    {row.name}
                    {row.short_code && (
                      <span className="ml-2 tabular-nums text-tiny font-normal text-faint">
                        {row.short_code}
                      </span>
                    )}
                  </td>
                  <td className="px-3 py-2 text-right tabular-nums text-muted">
                    {formatNumber(row.invoice_count)}
                  </td>
                  <td className="px-3 py-2 text-right tabular-nums text-ink">
                    {formatCurrency(row.invoiced)}
                  </td>
                  <td className="px-3 py-2 text-right tabular-nums text-success">
                    {formatCurrency(row.collected)}
                  </td>
                  <td
                    className={cn(
                      "px-3 py-2 text-right tabular-nums",
                      row.expenses > 0 ? "text-danger" : "text-muted",
                    )}
                  >
                    {formatCurrency(row.expenses)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}
