/**
 * Sélection des attributs d'une ligne de devis — cases à cocher.
 *
 * Chaque attribut déclaré sur le produit (Épaisseur, Couleur…) devient une
 * rangée de cases : **une seule valeur par attribut** (produit scalaire). Une
 * case cochée se décoche d'un clic, ce qui remet l'attribut en « non précisé »
 * sans vider les autres.
 *
 * - Le produit n'affiche que les attributs qu'il **déclare** : un sac de
 *   ciment ne propose jamais les couleurs d'une tôle.
 * - « Attributs non précisés » remet tout à zéro et facture le prix de base.
 * - Le prix affiché est la somme du prix de base et des écarts ; le serveur
 *   reste seul juge (il peut appliquer un prix absolu sur la combinaison).
 */
"use client";

import { Input } from "@/components/ui/input";
import { useProductAttributes } from "@/hooks/useCatalogue";
import type { Product, ProductAttribute } from "@/lib/types";
import { cn } from "@/lib/utils";

/** Prix retenus après application des écarts. */
export interface AttributeSelection {
  /** Valeurs cochées, dans l'ordre des attributs. */
  valueIds: number[];
  /** Libellé de la combinaison (« 0,30 mm / Bleu ») ou ``null``. */
  label: string | null;
  /** Prix unitaire calculé (``null`` si le produit n'a pas de prix). */
  unitPrice: number | null;
  /** Prix au mètre calculé. */
  pricePerMeter: number | null;
  /** Somme des écarts appliqués (pour l'explication affichée). */
  unitDelta: number;
  meterDelta: number;
}

/**
 * Construit la sélection à partir des valeurs cochées.
 *
 * Fonction pure : appelée au rendu (affichage) comme au clic (remontée au
 * parent), ce qui garantit que l'écran et l'état ne peuvent pas diverger.
 */
export function buildSelection(
  attributes: ProductAttribute[],
  product: Product | null,
  valueIds: number[],
): AttributeSelection {
  const chosen = attributes
    .map((attribute) => ({
      attribute,
      value: attribute.values.find((v) => valueIds.includes(v.id)),
    }))
    .filter((entry) => entry.value !== undefined);

  const unitDelta = chosen.reduce(
    (sum, entry) => sum + Number(entry.value?.price_delta ?? 0),
    0,
  );
  const meterDelta = chosen.reduce(
    (sum, entry) => sum + Number(entry.value?.price_per_meter_delta ?? 0),
    0,
  );

  const apply = (base: number | null | undefined, delta: number) =>
    base === null || base === undefined ? null : Math.max(Number(base) + delta, 0);

  return {
    valueIds: chosen.map((entry) => entry.value!.id),
    label: chosen.length ? chosen.map((entry) => entry.value!.value).join(" / ") : null,
    unitPrice: apply(product?.selling_price, unitDelta),
    pricePerMeter: apply(product?.price_per_meter, meterDelta),
    unitDelta,
    meterDelta,
  };
}

interface Props {
  /** Produit de la ligne (``null`` = ligne libre → rien à afficher). */
  product: Product | null;
  /** Valeurs cochées (état remonté au parent). */
  valueIds: number[];
  /** ``true`` quand la ligne se vend au mètre linéaire. */
  sellByLength: boolean;
  onChange: (selection: AttributeSelection) => void;
  disabled?: boolean;
}

export function VariantPicker({
  product,
  valueIds,
  sellByLength,
  onChange,
  disabled = false,
}: Props) {
  const { data: attributes = [], isLoading } = useProductAttributes(product?.id ?? null);

  // Produit sans attribut déclaré, chargement, ou ligne libre : aucune case.
  if (!product || isLoading || attributes.length === 0) return null;

  const selection = buildSelection(attributes, product, valueIds);

  const toggle = (attribute: ProductAttribute, valueId: number) => {
    const axis = new Set(attribute.values.map((v) => v.id));
    const next = valueIds.filter((id) => !axis.has(id));
    // Re-cliquer la case cochée = « non précisé » sur cet attribut.
    if (!valueIds.includes(valueId)) next.push(valueId);
    onChange(buildSelection(attributes, product, next));
  };

  const clearAll = () => onChange(buildSelection(attributes, product, []));

  const unspecified = valueIds.length === 0;
  const shownPrice = sellByLength ? selection.pricePerMeter : selection.unitPrice;
  const shownDelta = sellByLength ? selection.meterDelta : selection.unitDelta;



  return (
    <div className="mt-2 space-y-2 rounded-control border border-line bg-subtle/40 p-2.5">
      {attributes.map((attribute) => (
        <div
          key={attribute.property_id}
          className="flex flex-wrap items-center gap-x-3 gap-y-1"
        >
          <span className="w-24 shrink-0 text-tiny font-medium uppercase tracking-wide text-muted">
            {attribute.name}
          </span>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            {attribute.values.map((value) => {
              const checked = valueIds.includes(value.id);
              const delta = sellByLength
                ? Number(value.price_per_meter_delta)
                : Number(value.price_delta);
              return (
                <label
                  key={value.id}
                  className={cn(
                    "flex cursor-pointer items-center gap-1.5 text-small",
                    disabled && "cursor-not-allowed opacity-60",
                    checked ? "font-medium text-ink" : "text-muted",
                  )}
                >
                  <Input
                    type="checkbox"
                    className="h-3.5 w-3.5 accent-primary"
                    checked={checked}
                    disabled={disabled}
                    onChange={() => toggle(attribute, value.id)}
                  />
                  <span>{value.value}</span>
                  {delta !== 0 && (
                    <span className="tabular-nums text-micro text-faint">
                      {delta > 0 ? "+" : ""}
                      {delta.toLocaleString("fr-FR")}
                    </span>
                  )}
                </label>
              );
            })}
          </div>
        </div>
      ))}

      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line pt-2">
        <label className="flex cursor-pointer items-center gap-1.5 text-small text-muted">
          <Input
            type="checkbox"
            className="h-3.5 w-3.5 accent-primary"
            checked={unspecified}
            disabled={disabled}
            onChange={(event) => {
              if (event.target.checked) clearAll();
            }}
          />
          Attributs non précisés
        </label>
        {!unspecified && shownPrice !== null && (
          <span className="text-tiny text-muted">
            {selection.label}
            {shownDelta !== 0 && (
              <>
                {" · "}
                <span className="tabular-nums">
                  {shownDelta > 0 ? "+" : ""}
                  {shownDelta.toLocaleString("fr-FR")}
                </span>
              </>
            )}
            {sellByLength ? " /ml" : ""}
          </span>
        )}
      </div>
    </div>
  );
}
