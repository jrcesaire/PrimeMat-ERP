/** Titre et sous-total d'une section, dans le tableau d'un devis ou d'une facture. */
"use client";

import { Plus, X } from "lucide-react";

import { Input } from "@/components/ui/input";
import { formatCurrency } from "@/lib/utils";

interface SectionTitleRowProps {
  value: string;
  /** Nom utilisé si le titre reste vide. */
  fallback: string;
  colSpan: number;
  onChange: (value: string) => void;
  onRemove: () => void;
}

export function SectionTitleRow({
  value,
  fallback,
  colSpan,
  onChange,
  onRemove,
}: SectionTitleRowProps) {
  return (
    <tr className="border-b border-line bg-subtle">
      <td colSpan={colSpan} className="px-3 py-2">
        <div className="flex items-center gap-2">
          <Input
            aria-label="Titre de la section"
            className="h-8 max-w-md font-semibold"
            placeholder={`${fallback} — ex. Gros œuvre`}
            maxLength={200}
            // Section tout juste ajoutée : on saisit son titre aussitôt.
            autoFocus={value === ""}
            value={value}
            onChange={(event) => onChange(event.target.value)}
          />
          <button
            type="button"
            onClick={onRemove}
            aria-label={`Retirer la section ${value || fallback}`}
            title="Retirer la section (ses produits restent)"
            className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-control text-muted hover:bg-surface hover:text-ink"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      </td>
    </tr>
  );
}

interface SectionTotalRowProps {
  name: string;
  total: number;
  colSpan: number;
  /** Absent quand le bouton général d'ajout suit immédiatement. */
  onAddProduct?: () => void;
  addDisabled?: boolean;
}

export function SectionTotalRow({
  name,
  total,
  colSpan,
  onAddProduct,
  addDisabled,
}: SectionTotalRowProps) {
  return (
    <tr className="border-b border-line">
      <td colSpan={colSpan} className="px-3 py-2">
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
          {onAddProduct ? (
            <button
              type="button"
              onClick={onAddProduct}
              disabled={addDisabled}
              className="flex min-h-6 items-center gap-1 text-small font-medium text-primary hover:underline disabled:cursor-not-allowed disabled:text-faint disabled:no-underline"
            >
              <Plus className="h-3.5 w-3.5" />
              Ajouter un produit dans « {name} »
            </button>
          ) : (
            <span />
          )}
          <span className="text-body text-muted">
            Sous-total {name} :{" "}
            <span className="font-semibold text-ink">{formatCurrency(total)}</span>
          </span>
        </div>
      </td>
    </tr>
  );
}
