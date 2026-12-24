"use client";

import { X } from "lucide-react";
import { Input } from "@/components/ui/input";
import { NumberInput } from "@/components/ui/number-input";
import { HelpTip } from "@/components/ui/help-tip";
import type { ProductFormValues } from "@/lib/product-form";

/** Onglet « Prix » : grilles tarifaires propres au produit. */
export function PricesTab({
  values,
  update,
  disabled,
}: {
  values: ProductFormValues;
  update: (patch: Partial<ProductFormValues>) => void;
  disabled?: boolean;
}) {
  const setLine = (
    index: number,
    patch: Partial<(typeof values.priceLines)[number]>,
  ) => {
    update({
      priceLines: values.priceLines.map((line, position) =>
        position === index ? { ...line, ...patch } : line,
      ),
    });
  };

  return (
    <div className="space-y-4">
      <div className="overflow-x-auto rounded-card border border-line">
        <table className="w-full text-body">
          <thead className="border-b border-line bg-subtle text-micro uppercase tracking-[0.06em] text-muted">
            <tr>
              <th className="px-3 py-2 text-left font-semibold">Liste de prix</th>
              <th className="w-40 px-3 py-2 text-left font-semibold">
                <span className="inline-flex items-center gap-1">
                  Prix <HelpTip label="Nom explicite pour cette ligne de la liste de prix" />
                </span>
              </th>
              <th className="w-36 px-3 py-2 text-left font-semibold">
                <span className="inline-flex items-center gap-1">
                  Quantité min… <HelpTip label="Quantité minimale pour appliquer ce prix" />
                </span>
              </th>
              <th className="w-10 px-2 py-2" />
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {values.priceLines.length === 0 ? (
              <tr>
                <td colSpan={4} className="px-3 py-4 text-body text-muted">
                  Aucune ligne de prix. Le prix de vente par défaut s&apos;applique.
                </td>
              </tr>
            ) : (
              values.priceLines.map((line, index) => (
                <tr key={index}>
                  <td className="px-3 py-2">
                    <Input aria-label="Prix public, Grossiste, Promo"
                      value={line.label}
                      disabled={disabled}
                      placeholder="Prix public, Grossiste, Promo…"
                      onChange={(event) => setLine(index, { label: event.target.value })}
                    />
                  </td>
                  <td className="px-3 py-2">
                    <NumberInput aria-label="Prix unitaire"
                      min={0}
                      value={line.price}
                      disabled={disabled}
                      onChange={(value) => setLine(index, { price: value })}
                      className="w-28"
                    />
                  </td>
                  <td className="px-3 py-2">
                    <NumberInput aria-label="Quantité minimale"
                      min={1}
                      value={line.minQuantity}
                      disabled={disabled}
                      onChange={(value) => setLine(index, { minQuantity: value })}
                      className="w-24"
                    />
                  </td>
                  <td className="px-2 py-2 text-right">
                    {!disabled && (
                      <button
                        type="button"
                        className="rounded p-1 text-faint hover:bg-danger-soft hover:text-danger"
                        title="Supprimer la ligne"
                        onClick={() =>
                          update({
                            priceLines: values.priceLines.filter(
                              (_, position) => position !== index,
                            ),
                          })
                        }
                      >
                        <X className="h-4 w-4" />
                      </button>
                    )}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {!disabled && (
        <button
          type="button"
          className="inline-flex items-center gap-1 text-body font-medium text-primary hover:underline"
          onClick={() =>
            update({
              priceLines: [
                ...values.priceLines,
                { label: "", price: values.sellingPrice, minQuantity: 1 },
              ],
            })
          }
        >
          + Ajouter un prix
        </button>
      )}

      <p className="text-small text-muted">
        Les lignes sont appliquées par quantité minimale décroissante sur les
        documents de vente. Sans ligne correspondante, le prix de vente du
        produit est utilisé.
      </p>
    </div>
  );
}
