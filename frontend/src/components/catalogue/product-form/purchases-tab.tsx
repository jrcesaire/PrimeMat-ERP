"use client";

import { X } from "lucide-react";
import { NumberInput } from "@/components/ui/number-input";
import { Textarea } from "@/components/ui/textarea";
import { HelpTip } from "@/components/ui/help-tip";
import type { ProductFormValues } from "@/lib/product-form";
import type { ProductUnit } from "@/lib/types";

/** Onglet « Achats » : fournisseurs, quantités, politique de contrôle. */
export function PurchasesTab({
  values,
  update,
  suppliers,
  units,
  disabled,
}: {
  values: ProductFormValues;
  update: (patch: Partial<ProductFormValues>) => void;
  suppliers: { id: number; name: string }[];
  units: ProductUnit[];
  disabled?: boolean;
}) {
  const activeUnits = units.filter((unit) => unit.is_active);

  const setLine = (
    index: number,
    patch: Partial<(typeof values.suppliers)[number]>,
  ) => {
    update({
      suppliers: values.suppliers.map((line, position) =>
        position === index ? { ...line, ...patch } : line,
      ),
    });
  };

  return (
    <div className="space-y-8">
      <div className="overflow-x-auto rounded-card border border-line">
        <table className="w-full text-body">
          <thead className="border-b border-line bg-subtle text-micro uppercase tracking-[0.06em] text-muted">
            <tr>
              <th className="px-3 py-2 text-left font-semibold">Fournisseur</th>
              <th className="w-28 px-3 py-2 text-left font-semibold">Quantité</th>
              <th className="w-36 px-3 py-2 text-left font-semibold">Unité</th>
              <th className="w-32 px-3 py-2 text-left font-semibold">Prix unitaire</th>
              <th className="w-24 px-3 py-2 text-left font-semibold">
                <span className="inline-flex items-center gap-1">
                  Délai <HelpTip label="Délai de livraison du fournisseur, en jours" />
                </span>
              </th>
              <th className="w-20 px-3 py-2 text-left font-semibold">
                <span className="inline-flex items-center gap-1">
                  Principal <HelpTip label="Un seul fournisseur principal par produit" />
                </span>
              </th>
              <th className="w-10 px-2 py-2" />
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {values.suppliers.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-3 py-4 text-body text-muted">
                  Aucun fournisseur associé.
                </td>
              </tr>
            ) : (
              values.suppliers.map((line, index) => (
                <tr key={index}>
                  <td className="px-3 py-2">
                    <select aria-label="Fournisseur"
                      value={line.supplierId || ""}
                      disabled={disabled}
                      onChange={(event) =>
                        setLine(index, { supplierId: Number(event.target.value) })
                      }
                      className="w-full rounded-control border border-line bg-surface px-2 py-1.5 text-body"
                    >
                      <option value="">— Choisir —</option>
                      {suppliers.map((supplier) => (
                        <option key={supplier.id} value={supplier.id}>
                          {supplier.name}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td className="px-3 py-2">
                    <NumberInput aria-label="Quantité"
                      min={0}
                      value={line.quantity ?? 0}
                      disabled={disabled}
                      onChange={(value) => setLine(index, { quantity: value })}
                      className="w-24"
                    />
                  </td>
                  <td className="px-3 py-2">
                    <select aria-label="Unité"
                      value={line.unitId ?? ""}
                      disabled={disabled}
                      onChange={(event) =>
                        setLine(index, {
                          unitId: event.target.value
                            ? Number(event.target.value)
                            : null,
                        })
                      }
                      className="w-full rounded-control border border-line bg-surface px-2 py-1.5 text-body"
                    >
                      <option value="">Unité(s)</option>
                      {activeUnits.map((unit) => (
                        <option key={unit.id} value={unit.id}>
                          {unit.name}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td className="px-3 py-2">
                    <NumberInput aria-label="Prix unitaire"
                      min={0}
                      value={line.purchasePrice ?? 0}
                      disabled={disabled}
                      onChange={(value) =>
                        setLine(index, { purchasePrice: value })
                      }
                      className="w-28"
                    />
                  </td>
                  <td className="px-3 py-2">
                    <NumberInput aria-label="Délai (jours)"
                      min={0}
                      value={line.leadTimeDays ?? 0}
                      disabled={disabled}
                      onChange={(value) =>
                        setLine(index, { leadTimeDays: value })
                      }
                      className="w-20"
                    />
                  </td>
                  <td className="px-3 py-2">
                    <input
                      type="radio"
                      name="primary_supplier"
                      checked={line.isPrimary}
                      disabled={disabled}
                      onChange={() =>
                        update({
                          suppliers: values.suppliers.map((item, position) => ({
                            ...item,
                            isPrimary: position === index,
                          })),
                        })
                      }
                      className="h-4 w-4 accent-primary"
                      aria-label="Fournisseur principal"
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
                            suppliers: values.suppliers.filter(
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
              suppliers: [
                ...values.suppliers,
                {
                  supplierId: 0,
                  quantity: 1,
                  unitId: values.purchaseUnitId,
                  purchasePrice: values.purchasePrice || null,
                  leadTimeDays: 0,
                  isPrimary: values.suppliers.length === 0,
                },
              ],
            })
          }
        >
          + Ajouter une ligne
        </button>
      )}

      <div className="grid grid-cols-1 gap-8 border-t border-line pt-6 lg:grid-cols-2">
        <div>
          <p className="mb-2 text-micro font-semibold uppercase tracking-wide text-muted">
            Factures fournisseurs
          </p>
          <div className="flex items-center gap-1.5">
            <span className="text-body font-medium text-muted">Politique de contrôle</span>
            <HelpTip label="Comparaison des factures fournisseurs aux quantités commandées ou reçues." />
          </div>
          <div className="mt-2 space-y-2 text-body text-ink">
            <label className="flex items-center gap-2">
              <input
                type="radio"
                name="purchase_control"
                checked={values.purchaseControlPolicy === "ordered"}
                disabled={disabled}
                onChange={() => update({ purchaseControlPolicy: "ordered" })}
                className="h-4 w-4 accent-primary"
              />
              Sur base des quantités commandées
            </label>
            <label className="flex items-center gap-2">
              <input
                type="radio"
                name="purchase_control"
                checked={values.purchaseControlPolicy === "received"}
                disabled={disabled}
                onChange={() => update({ purchaseControlPolicy: "received" })}
                className="h-4 w-4 accent-primary"
              />
              Sur base des quantités reçues
            </label>
          </div>
        </div>

        <div>
          <p className="mb-2 text-micro font-semibold uppercase tracking-wide text-muted">
            Description des achats
          </p>
          <Textarea aria-label="Cette note est ajoutée aux bons de commande"
            rows={4}
            value={values.purchaseDescription}
            disabled={disabled}
            onChange={(event) =>
              update({ purchaseDescription: event.target.value })
            }
            placeholder="Cette note est ajoutée aux bons de commande."
          />
        </div>
      </div>
    </div>
  );
}
