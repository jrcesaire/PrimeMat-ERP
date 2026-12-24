/**
 * Éditeurs de ligne de devis — coupes BAC multi-longueurs et pièce standard.
 */
"use client";
import { NumberInput } from "@/components/ui/number-input";

import { Plus, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { formatCurrency, formatNumber } from "@/lib/utils";
import type { Product } from "@/lib/types";

export interface CutState {
  key: number;
  quantity: number;
  length: number;
}

export interface LineState {
  key: number;
  product_id: number | null;
  /** Variante du produit (aucune = produit de base). */
  variant_id: number | null;
  /** Libellé de variante (instantané) — affichage en édition. */
  variant_name: string | null;
  /** Valeurs d'attributs cochées (une par attribut, « produit scalaire »). */
  variant_value_ids: number[];
  /** Titre de la section qui commence à cette ligne. */
  section?: string;
  description: string;
  sell_by_length: boolean;
  standard_piece: boolean;
  quantity: number;
  unit_price: number;
  discount_percent: number;
  cuts: CutState[];
}

interface CutsEditorProps {
  line: LineState;
  onLineChange: (patch: Partial<LineState>) => void;
}

/** Éditeur des sous-lignes « quantité de pièces × longueur » (tôles BAC / au ml). */
export function CutsEditor({ line, onLineChange }: CutsEditorProps) {
  const price = Number(line.unit_price) || 0;

  const updateCut = (cutKey: number, patch: Partial<CutState>) =>
    onLineChange({
      cuts: line.cuts.map((c) => (c.key === cutKey ? { ...c, ...patch } : c)),
    });

  const removeCut = (cutKey: number) =>
    onLineChange({ cuts: line.cuts.filter((c) => c.key !== cutKey) });

  const addCut = () =>
    onLineChange({ cuts: [...line.cuts, { key: Date.now(), quantity: 1, length: 0 }] });

  return (
    <div>
      <table className="w-full text-body">
        <thead>
          <tr className="text-left text-micro uppercase tracking-[0.06em] text-muted">
            <th className="pb-1">Qté pièces</th>
            <th className="pb-1">Longueur (m)</th>
            <th className="pb-1 text-right">Total partiel</th>
            <th className="pb-1"></th>
          </tr>
        </thead>
        <tbody>
          {line.cuts.map((cut) => (
            <tr key={cut.key}>
              <td className="py-1 pr-2">
                <NumberInput aria-label="Quantité"
                  min={1}
                  className="h-8 w-24"
                  value={cut.quantity}
                  onChange={(v) => updateCut(cut.key, { quantity: v })}
                />
              </td>
              <td className="py-1 pr-2">
                <NumberInput aria-label="Longueur"
                  min={0}
                  step="0.01"
                  className="h-8 w-28"
                  value={cut.length}
                  onChange={(v) => updateCut(cut.key, { length: v })}
                />
              </td>
              <td className="py-1 text-right text-muted">
                {formatCurrency(
                  (Number(cut.quantity) || 0) * (Number(cut.length) || 0) * price,
                )}
              </td>
              <td className="py-1 text-right">
                <button
                  onClick={() => removeCut(cut.key)}
                  className="text-faint hover:text-danger"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <Button
        size="sm"
        variant="outline"
        className="mt-2 flex items-center gap-1"
        onClick={addCut}
      >
        <Plus className="h-3.5 w-3.5" />
        Ajouter une longueur
      </Button>
    </div>
  );
}

interface StandardPieceEditorProps {
  line: LineState;
  product: Product | null;
  totalLength: number;
  subtotal: number;
  onLineChange: (patch: Partial<LineState>) => void;
}

/** Vente à la pièce standard (mode dual) — facturée au prorata du ml. */
export function StandardPieceEditor({
  line,
  product,
  totalLength,
  subtotal,
  onLineChange,
}: StandardPieceEditorProps) {
  return (
    <div className="flex items-end gap-3">
      <div className="w-40">
        <label htmlFor="sales-line-editors-1" className="mb-1 block text-small font-medium text-muted">
          Nombre de pièces
        </label>
        <NumberInput id="sales-line-editors-1"
          min={1}
          value={line.quantity}
          onChange={(v) => onLineChange({ quantity: v })}
        />
      </div>
      <p className="pb-2.5 text-small text-muted">
        {formatNumber(line.quantity)} × {formatNumber(product?.unit_length ?? 0, 2)} m ={" "}
        <strong>{formatNumber(totalLength, 2)} m</strong> → {formatCurrency(subtotal)}
      </p>
    </div>
  );
}