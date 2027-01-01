/**
 * Tableau de disponibilité : produits × établissement sélectionné.
 *
 * Chaque ligne dit trois choses — ce qu'est le produit, ce que le socle en
 * permet, et ce que ce site en fait. La bascule ne modifie que la troisième :
 * un produit en brouillon ou non vendable au socle reste invendable, et l'écran
 * l'écrit au lieu de laisser croire que le bouton suffit.
 */
"use client";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  SELLABILITY_HINTS,
  SELLABILITY_LABELS,
  nextToggle,
  sellability,
} from "@/lib/availability";
import type { AvailabilityItem } from "@/lib/types";

const HEAD = "px-3 py-2.5 text-micro font-semibold uppercase tracking-wide text-faint";

const BADGE_VARIANT = {
  sellable: "success",
  removed_here: "secondary",
  sales_disabled: "warning",
  draft: "warning",
} as const;

export function AvailabilityTable({
  items,
  selected,
  onSelect,
  onToggle,
  busyId,
}: {
  items: AvailabilityItem[];
  selected: Set<number>;
  onSelect: (productId: number, checked: boolean) => void;
  onToggle: (productId: number, isActive: boolean) => void;
  busyId: number | null;
}) {
  const allSelected = items.length > 0 && items.every((item) => selected.has(item.product_id));

  return (
    <div className="relative overflow-x-auto rounded-card border border-line bg-surface">
      <table className="w-full border-collapse text-left">
        <caption className="sr-only">
          Produits du catalogue et leur disponibilité pour l&apos;établissement
          sélectionné
        </caption>
        <thead>
          <tr className="border-b border-line">
            <th scope="col" className="w-10 px-3 py-2.5">
              <input
                type="checkbox"
                aria-label="Tout sélectionner sur cette page"
                className="h-4 w-4 rounded border-line"
                checked={allSelected}
                onChange={(event) =>
                  items.forEach((item) => onSelect(item.product_id, event.target.checked))
                }
              />
            </th>
            <th scope="col" className={HEAD}>
              Produit
            </th>
            <th scope="col" className={HEAD}>
              Catégorie
            </th>
            <th scope="col" className={HEAD}>
              État pour ce site
            </th>
            <th scope="col" className="px-3 py-2.5">
              <span className="sr-only">Action</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => {
            const state = sellability(item);
            return (
              <tr
                key={item.product_id}
                className="border-b border-line last:border-0 hover:bg-subtle"
              >
                <td className="px-3 py-2.5">
                  <input
                    type="checkbox"
                    aria-label={`Sélectionner ${item.name}`}
                    className="h-4 w-4 rounded border-line"
                    checked={selected.has(item.product_id)}
                    onChange={(event) =>
                      onSelect(item.product_id, event.target.checked)
                    }
                  />
                </td>
                <td className="px-3 py-2.5">
                  <span className="block text-body font-medium text-ink">
                    {item.name}
                  </span>
                  <span className="block tabular-nums text-tiny text-faint">
                    {item.reference}
                  </span>
                </td>
                <td className="px-3 py-2.5 text-small text-muted">
                  {item.category_name ?? "—"}
                </td>
                <td className="px-3 py-2.5">
                  <span title={SELLABILITY_HINTS[state]}>
                    <Badge variant={BADGE_VARIANT[state]}>
                      {SELLABILITY_LABELS[state]}
                    </Badge>
                  </span>
                </td>
                <td className="px-3 py-2.5 text-right">
                  <Button
                    variant={item.is_active_for_agency ? "ghost" : "secondary"}
                    size="sm"
                    loading={busyId === item.product_id}
                    onClick={() => onToggle(item.product_id, nextToggle(item))}
                  >
                    {item.is_active_for_agency ? "Retirer du site" : "Rendre disponible"}
                  </Button>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
