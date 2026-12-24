"use client";

import { NumberInput } from "@/components/ui/number-input";
import { Textarea } from "@/components/ui/textarea";
import { HelpTip } from "@/components/ui/help-tip";
import type { ProductFormValues } from "@/lib/product-form";
import type { User, Warehouse } from "@/lib/types";

/** Onglet « Inventaire » : logistique, emplacements et descriptions. */
export function InventoryTab({
  values,
  update,
  warehouses,
  users,
  disabled,
}: {
  values: ProductFormValues;
  update: (patch: Partial<ProductFormValues>) => void;
  warehouses: Warehouse[];
  users: User[];
  disabled?: boolean;
}) {
  return (
    <div className="space-y-8">
      <div className="grid grid-cols-1 gap-8 lg:grid-cols-2">
        <div className="space-y-5">
          <p className="text-micro font-semibold uppercase tracking-wide text-muted">
            Logistique
          </p>

          <div>
            <div className="mb-1 flex items-center gap-1.5">
              <span className="text-body font-medium text-muted">Responsable</span>
              <HelpTip label="Utilisateur responsable du suivi de l'inventaire." />
            </div>
            <select aria-label="Responsable"
              value={values.inventoryResponsibleId ?? ""}
              disabled={disabled}
              onChange={(event) =>
                update({
                  inventoryResponsibleId: event.target.value
                    ? Number(event.target.value)
                    : null,
                })
              }
              className="w-full rounded-control border border-line bg-surface px-3 py-2 text-body"
            >
              <option value="">— Aucun —</option>
              {users.map((user) => (
                <option key={user.id} value={user.id}>
                  {[user.first_name, user.last_name].filter(Boolean).join(" ") ||
                    user.email}
                </option>
              ))}
            </select>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <span className="mb-1 block text-body font-medium text-muted">Poids</span>
              <div className="flex items-center gap-2">
                <NumberInput aria-label="Poids"
                  min={0}
                  step="0.001"
                  value={values.weight ?? 0}
                  disabled={disabled}
                  onChange={(value) => update({ weight: value })}
                  className="w-24"
                />
                <span className="text-body text-muted">kg</span>
              </div>
            </div>
            <div>
              <span className="mb-1 block text-body font-medium text-muted">Volume</span>
              <div className="flex items-center gap-2">
                <NumberInput aria-label="Volume"
                  min={0}
                  step="0.001"
                  value={values.volume ?? 0}
                  disabled={disabled}
                  onChange={(value) => update({ volume: value })}
                  className="w-24"
                />
                <span className="text-body text-muted">m³</span>
              </div>
            </div>
          </div>

          <div>
            <div className="mb-1 flex items-center gap-1.5">
              <span className="text-body font-medium text-muted">
                Délai de livraison au client
              </span>
              <HelpTip label="Délai indicatif communiqué au client, en jours." />
            </div>
            <div className="flex items-center gap-2">
              <NumberInput aria-label="Délai de livraison au client"
                min={0}
                value={values.customerLeadTimeDays ?? 0}
                disabled={disabled}
                onChange={(value) => update({ customerLeadTimeDays: value })}
                className="w-24"
              />
              <span className="text-body text-muted">jours</span>
            </div>
          </div>
        </div>

        <div className="space-y-5">
          <p className="text-micro font-semibold uppercase tracking-wide text-muted">
            Emplacements de contrepartie
          </p>

          <div>
            <div className="mb-1 flex items-center gap-1.5">
              <span className="text-body font-medium text-muted">
                Emplacement de production
              </span>
              <HelpTip label="Entrepôt utilisé pour la production ou l'assemblage." />
            </div>
            <select aria-label="Emplacement de production"
              value={values.productionWarehouseId ?? ""}
              disabled={disabled}
              onChange={(event) =>
                update({
                  productionWarehouseId: event.target.value
                    ? Number(event.target.value)
                    : null,
                })
              }
              className="w-full rounded-control border border-line bg-surface px-3 py-2 text-body"
            >
              <option value="">— Aucun —</option>
              {warehouses.map((warehouse) => (
                <option key={warehouse.id} value={warehouse.id}>
                  {warehouse.name}
                </option>
              ))}
            </select>
          </div>

          <div>
            <div className="mb-1 flex items-center gap-1.5">
              <span className="text-body font-medium text-muted">
                Emplacement d&apos;inventaire
              </span>
              <HelpTip label="Entrepôt où le stock est comptabilisé." />
            </div>
            <select aria-label="Emplacement d'inventaire"
              value={values.inventoryWarehouseId ?? ""}
              disabled={disabled}
              onChange={(event) =>
                update({
                  inventoryWarehouseId: event.target.value
                    ? Number(event.target.value)
                    : null,
                })
              }
              className="w-full rounded-control border border-line bg-surface px-3 py-2 text-body"
            >
              <option value="">— Aucun —</option>
              {warehouses.map((warehouse) => (
                <option key={warehouse.id} value={warehouse.id}>
                  {warehouse.name}
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>
      <div className="grid grid-cols-1 gap-8 border-t border-line pt-6 lg:grid-cols-2">
        <div>
          <p className="mb-2 text-micro font-semibold uppercase tracking-wide text-muted">
            Description pour les réceptions
          </p>
          <Textarea aria-label="Cette note est ajoutée aux bons de réception (par ex. où stocker les produits dans l'entrepôt)"
            rows={4}
            value={values.receiptDescription}
            disabled={disabled}
            onChange={(event) =>
              update({ receiptDescription: event.target.value })
            }
            placeholder="Cette note est ajoutée aux bons de réception (par ex. où stocker les produits dans l'entrepôt)."
          />
        </div>
        <div>
          <p className="mb-2 text-micro font-semibold uppercase tracking-wide text-muted">
            Description pour les bons de livraison
          </p>
          <Textarea aria-label="Cette note est ajoutée aux bons de livraison"
            rows={4}
            value={values.deliveryDescription}
            disabled={disabled}
            onChange={(event) =>
              update({ deliveryDescription: event.target.value })
            }
            placeholder="Cette note est ajoutée aux bons de livraison."
          />
        </div>
      </div>
    </div>
  );
}
