/**
 * Configuration d'un produit sur une ligne de devis — fenêtre modale.
 *
 * Comme sur la facture : le crayon de la ligne ouvre ce dialogue, qui présente
 * les attributs du produit en **choix unique par attribut** (avec une option
 * « … non précisée » par axe), la quantité, et le prix recalculé en direct.
 *
 * Règles :
 * - un produit sans attribut déclaré n'affiche aucune section d'attributs ;
 * - une valeur porte un écart (« +2 500 ») ajouté au prix du produit ;
 * - « Confirmer » remonte la sélection et la quantité au parent, qui reste
 *   seul à décider du prix final (le serveur refait le calcul).
 */
"use client";

import { useEffect, useState } from "react";

import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { NumberInput } from "@/components/ui/number-input";
import { buildSelection, type AttributeSelection } from "@/components/sales/variant-picker";
import { useProductAttributes } from "@/hooks/useCatalogue";
import type { Product } from "@/lib/types";
import { formatCurrency } from "@/lib/utils";

interface Props {
  open: boolean;
  onClose: () => void;
  product: Product | null;
  valueIds: number[];
  quantity: number;
  sellByLength: boolean;
  onConfirm: (selection: AttributeSelection, quantity: number) => void;
}

export function ProductConfigDialog({
  open,
  onClose,
  product,
  valueIds,
  quantity,
  sellByLength,
  onConfirm,
}: Props) {
  const { data: attributes = [] } = useProductAttributes(product?.id ?? null);
  const [draft, setDraft] = useState<number[]>(valueIds);
  const [qty, setQty] = useState<number>(quantity || 1);

  // Chaque ouverture repart de l'état de la ligne : le dialogue est unique et
  // réutilisé d'une ligne à l'autre, il ne doit rien retenir.
  useEffect(() => {
    if (open) {
      setDraft(valueIds);
      setQty(quantity || 1);
    }
  }, [open, valueIds, quantity]);

  if (!product) return null;

  const selection = buildSelection(attributes, product, draft);
  const unitPrice = sellByLength ? selection.pricePerMeter : selection.unitPrice;
  const total = (unitPrice ?? 0) * qty;
  const heading = selection.label
    ? `${product.name} (${selection.label})`
    : product.name;

  /** Une seule valeur par attribut ; choisir « non précisée » vide l'axe. */
  const pick = (propertyId: number, valueId: number | null) => {
    const attribute = attributes.find((a) => a.property_id === propertyId);
    if (!attribute) return;
    const axis = new Set(attribute.values.map((v) => v.id));
    const next = draft.filter((id) => !axis.has(id));
    if (valueId !== null) next.push(valueId);
    setDraft(next);
  };


  return (
    <Dialog open={open} onOpenChange={(value) => !value && onClose()}>
      <DialogContent className="max-w-2xl">
        <DialogHeader>
          <DialogTitle>Configurez votre produit</DialogTitle>
          <DialogDescription className="sr-only">
            Choisissez les attributs et la quantité, puis confirmez.
          </DialogDescription>
        </DialogHeader>

        {/* Produit + prix + quantité */}
        <div className="flex items-start gap-4">
          <div className="flex h-24 w-24 shrink-0 items-center justify-center rounded-control border border-line bg-subtle text-micro uppercase tracking-wide text-faint">
            Visuel
          </div>
          <div className="min-w-0 flex-1">
            <p className="text-tiny uppercase tracking-wide text-muted">Produit</p>
            <p className="text-body font-medium text-ink">{heading}</p>
          </div>
          <div className="flex flex-col items-end gap-1">
            <span className="text-body font-semibold tabular-nums text-ink">
              {formatCurrency(unitPrice ?? 0)}
              {sellByLength ? "/ml" : ""}
            </span>
            <div className="flex items-center gap-1">
              <Button
                type="button"
                size="sm"
                variant="outline"
                className="h-7 w-7 p-0"
                onClick={() => setQty((value) => Math.max(1, value - 1))}
              >
                −
              </Button>
              <NumberInput aria-label="Quantité"
                min={1}
                className="h-7 w-16 text-center"
                value={qty}
                onChange={setQty}
              />
              <Button
                type="button"
                size="sm"
                variant="outline"
                className="h-7 w-7 p-0"
                onClick={() => setQty((value) => value + 1)}
              >
                +
              </Button>
            </div>
          </div>
        </div>

        {/* Attributs : un choix unique par axe, « non précisée » inclus */}
        {attributes.length === 0 ? (
          <p className="rounded-control bg-subtle px-3 py-2 text-small text-muted">
            Ce produit n&apos;a pas d&apos;attribut déclaré : il se vend tel quel.
          </p>
        ) : (
          <div className="space-y-3">
            {attributes.map((attribute) => {
              const chosen = attribute.values.find((value) => draft.includes(value.id));
              return (
                <div key={attribute.property_id}>
                  <p className="text-small font-medium text-ink">{attribute.name}</p>
                  <div className="mt-1 flex flex-wrap gap-x-4 gap-y-1">
                    {attribute.values.map((value) => {
                      const delta = sellByLength
                        ? Number(value.price_per_meter_delta)
                        : Number(value.price_delta);
                      const active = chosen?.id === value.id;
                      return (
                        <label
                          key={value.id}
                          className="flex cursor-pointer items-center gap-1.5 text-small text-muted"
                        >
                          <input
                            type="radio"
                            name={`attr-${attribute.property_id}`}
                            className="h-3.5 w-3.5 accent-primary"
                            checked={active}
                            onChange={() => pick(attribute.property_id, value.id)}
                          />
                          <span className={active ? "font-medium text-ink" : ""}>
                            {value.value}
                          </span>
                          {delta !== 0 && (
                            <span className="rounded-chip bg-subtle px-1.5 text-micro tabular-nums text-muted">
                              {delta > 0 ? "+" : ""}
                              {delta.toLocaleString("fr-FR")}
                            </span>
                          )}
                        </label>
                      );
                    })}
                    <label className="flex cursor-pointer items-center gap-1.5 text-small text-muted">
                      <input
                        type="radio"
                        name={`attr-${attribute.property_id}`}
                        className="h-3.5 w-3.5 accent-primary"
                        checked={!chosen}
                        onChange={() => pick(attribute.property_id, null)}
                      />
                      <span>{attribute.name} non précisée</span>
                    </label>
                  </div>
                </div>
              );
            })}
          </div>
        )}

        <DialogFooter className="flex-wrap items-center justify-between gap-2 sm:justify-between">
          <div className="flex items-center gap-3">
            <Button type="button" onClick={() => onConfirm(selection, qty)}>
              Confirmer
            </Button>
            <Button type="button" variant="outline" onClick={onClose}>
              Annuler
            </Button>
          </div>
          <span className="text-body text-muted">
            Total : <strong className="text-ink">{formatCurrency(total)}</strong>
          </span>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
