"use client";

import { useState } from "react";
import { X } from "lucide-react";
import { Input } from "@/components/ui/input";
import { NumberInput } from "@/components/ui/number-input";
import { Textarea } from "@/components/ui/textarea";
import { HelpTip } from "@/components/ui/help-tip";
import type { ProductFormValues } from "@/lib/product-form";
import type { ProductUnit, TaxItem } from "@/lib/types";

export interface FlatCategory {
  id: number;
  name: string;
  depth: number;
  saleMode: string;
}

function TaxTags({
  label,
  help,
  selected,
  onChange,
  taxes,
  disabled,
}: {
  label: string;
  help: string;
  selected: number[];
  onChange: (ids: number[]) => void;
  taxes: TaxItem[];
  disabled?: boolean;
}) {
  const [pick, setPick] = useState("");
  const available = taxes.filter((tax) => !selected.includes(tax.id));

  return (
    <div>
      <div className="mb-1 flex items-center gap-1.5">
        <span className="text-body font-medium text-muted">{label}</span>
        <HelpTip label={help} />
      </div>
      <div className="flex flex-wrap items-center gap-1.5">
        {selected.map((taxId) => {
          const tax = taxes.find((item) => item.id === taxId);
          return (
            <span
              key={taxId}
              className="inline-flex items-center gap-1 rounded-chip bg-subtle px-2 py-0.5 text-small text-ink"
            >
              {tax ? `${tax.rate}%` : `Taxe ${taxId}`}
              {!disabled && (
                <button
                  type="button"
                  className="text-faint hover:text-danger"
                  title="Retirer la taxe"
                  onClick={() => onChange(selected.filter((id) => id !== taxId))}
                >
                  <X className="h-3 w-3" />
                </button>
              )}
            </span>
          );
        })}
        {!disabled && available.length > 0 && (
          <select aria-label={label}
            value={pick}
            onChange={(event) => {
              const value = Number(event.target.value);
              if (value) onChange([...selected, value]);
              setPick("");
            }}
            className="h-7 rounded-control border border-line bg-surface px-2 text-small text-muted"
          >
            <option value="">+ Ajouter</option>
            {available.map((tax) => (
              <option key={tax.id} value={tax.id}>
                {tax.name} ({tax.rate}%)
              </option>
            ))}
          </select>
        )}
        {taxes.length === 0 && (
          <span className="text-small text-faint">Aucune taxe configurée.</span>
        )}
      </div>
    </div>
  );
}

export function GeneralTab({
  values,
  update,
  categories,
  units,
  taxes,
  reference,
  disabled,
  saleMode,
}: {
  values: ProductFormValues;
  update: (patch: Partial<ProductFormValues>) => void;
  categories: FlatCategory[];
  units: ProductUnit[];
  taxes: TaxItem[];
  reference?: string | null;
  disabled?: boolean;
  saleMode: "unit" | "length" | "dual";
}) {
  const activeUnits = units.filter((unit) => unit.is_active);
  const isService = values.productType === "service";

  return (
    <div className="space-y-8">
      <div className="grid grid-cols-1 gap-8 lg:grid-cols-2">
        {/* Colonne gauche */}
        <div className="space-y-6">
          <div>
            <div className="mb-2 flex items-center gap-1.5">
              <span className="text-body font-medium text-muted">Type de produit</span>
              <HelpTip label="Biens : article physique. Service : prestation sans stock. Combo : ensemble d'articles." />
            </div>
            <div className="flex flex-wrap items-center gap-5 text-body text-ink">
              {[
                ["goods", "Biens"],
                ["service", "Service"],
                ["combo", "Combo"],
              ].map(([value, label]) => (
                <label key={value} className="flex items-center gap-1.5">
                  <input
                    type="radio"
                    name="product_type"
                    checked={values.productType === value}
                    disabled={disabled}
                    onChange={() =>
                      update({
                        productType: value,
                        ...(value === "service" ? { trackInventory: false } : {}),
                      })
                    }
                    className="h-4 w-4 accent-primary"
                  />
                  {label}
                </label>
              ))}
            </div>
          </div>

          <div>
            <div className="mb-1 flex items-center gap-1.5">
              <span className="text-body font-medium text-muted">Politique de facturation</span>
              <HelpTip label="Base de facturation des quantités vendues." />
            </div>
            <select aria-label="Politique de facturation"
              value={values.billingPolicy}
              disabled={disabled}
              onChange={(event) => update({ billingPolicy: event.target.value })}
              className="w-full rounded-control border border-line bg-surface px-3 py-2 text-body"
            >
              <option value="ordered">Quantités commandées</option>
              <option value="received">Quantités livrées</option>
            </select>
          </div>

          <label className="flex items-center gap-2 text-body text-ink">
            <input
              type="checkbox"
              checked={values.trackInventory}
              disabled={disabled || isService}
              onChange={(event) => update({ trackInventory: event.target.checked })}
              className="h-4 w-4 rounded border-line accent-primary"
            />
            Suivre l&apos;inventaire
            <HelpTip label="Un service ne peut pas suivre d'inventaire." />
          </label>
        </div>

        {/* Colonne droite */}
        <div className="space-y-5">
          {saleMode !== "length" && (
          <div>
            <div className="mb-1 flex items-center gap-1.5">
              <span className="text-body font-medium text-muted">Prix de vente</span>
              <HelpTip label="Prix appliqué par défaut à la vente." />
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <NumberInput aria-label="Prix de vente"
                min={0}
                value={values.sellingPrice}
                onChange={(value) => update({ sellingPrice: value })}
                disabled={disabled}
                className="w-32"
              />
              <span className="text-body text-muted">FCFA</span>
              <span className="text-body text-muted">par</span>
              <select aria-label="Unité de vente"
                value={values.saleUnitId ?? ""}
                disabled={disabled}
                onChange={(event) =>
                  update({
                    saleUnitId: event.target.value
                      ? Number(event.target.value)
                      : null,
                  })
                }
                className="rounded-control border border-line bg-surface px-2 py-1.5 text-body"
              >
                <option value="">Unité(s)</option>
                {activeUnits.map((unit) => (
                  <option key={unit.id} value={unit.id}>
                    {unit.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          )}

          {saleMode !== "unit" && (
            <div>
              <div className="mb-1 flex items-center gap-1.5">
                <span className="text-body font-medium text-muted">
                  Prix au mètre linéaire
                </span>
                <HelpTip label="Prix appliqué au mètre linéaire (tôles, profilés)." />
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <NumberInput aria-label="Prix au mètre linéaire"
                  min={0}
                  value={values.pricePerMeter}
                  onChange={(value) => update({ pricePerMeter: value })}
                  disabled={disabled}
                  className="w-32"
                />
                <span className="text-body text-muted">FCFA / ml</span>
              </div>
            </div>
          )}

          {saleMode === "dual" && (
            <div>
              <span className="mb-1 block text-body font-medium text-muted">
                Longueur standard d&apos;une pièce
              </span>
              <div className="flex items-center gap-2">
                <NumberInput aria-label="Longueur standard d'une pièce"
                  min={0}
                  step="0.01"
                  value={values.unitLength}
                  onChange={(value) => update({ unitLength: value })}
                  disabled={disabled}
                  className="w-24"
                />
                <span className="text-body text-muted">m</span>
              </div>
            </div>
          )}

          <TaxTags
            label="Taxes de vente"
            help="Taxes appliquées sur les factures de vente."
            selected={values.taxesSale}
            onChange={(ids) => update({ taxesSale: ids })}
            taxes={taxes}
            disabled={disabled}
          />

          <div>
            <div className="mb-1 flex items-center gap-1.5">
              <span className="text-body font-medium text-muted">Coût</span>
              <HelpTip label="Coût d'achat ou de revient du produit." />
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <NumberInput aria-label="Coût"
                min={0}
                value={values.purchasePrice}
                onChange={(value) => update({ purchasePrice: value })}
                disabled={disabled}
                className="w-32"
              />
              <span className="text-body text-muted">FCFA</span>
              <span className="text-body text-muted">par</span>
              <select aria-label="Unité d'achat"
                value={values.purchaseUnitId ?? ""}
                disabled={disabled}
                onChange={(event) =>
                  update({
                    purchaseUnitId: event.target.value
                      ? Number(event.target.value)
                      : null,
                  })
                }
                className="rounded-control border border-line bg-surface px-2 py-1.5 text-body"
              >
                <option value="">Unité(s)</option>
                {activeUnits.map((unit) => (
                  <option key={unit.id} value={unit.id}>
                    {unit.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <TaxTags
            label="Taxes d'achat"
            help="Taxes appliquées sur les factures fournisseurs."
            selected={values.taxesPurchase}
            onChange={(ids) => update({ taxesPurchase: ids })}
            taxes={taxes}
            disabled={disabled}
          />

          <div>
            <span className="mb-1 block text-body font-medium text-muted">Catégorie</span>
            <select aria-label="Catégorie"
              value={values.categoryId ?? ""}
              disabled={disabled}
              onChange={(event) =>
                update({
                  categoryId: event.target.value
                    ? Number(event.target.value)
                    : null,
                })
              }
              className="w-full rounded-control border border-line bg-surface px-3 py-2 text-body"
            >
              <option value="">— Choisir —</option>
              {categories.map((category) => (
                <option key={category.id} value={category.id}>
                  {"\u00A0".repeat(category.depth * 4)}
                  {category.name}
                </option>
              ))}
            </select>
          </div>

          <div>
            <span className="mb-1 block text-body font-medium text-muted">Référence</span>
            <p className="rounded-control border border-line bg-subtle/50 px-3 py-2 text-body text-ink">
              {reference || "Générée automatiquement (PRD-…)"}
            </p>
          </div>

          <div>
            <span className="mb-1 block text-body font-medium text-muted">Code-barres</span>
            <Input aria-label="Code-barres"
              value={values.barcode}
              disabled={disabled}
              onChange={(event) => update({ barcode: event.target.value })}
              placeholder="Scanner ou saisir le code"
            />
          </div>

          <div>
            <span className="mb-1 block text-body font-medium text-muted">Société</span>
            <select aria-label="Société"
              value={values.isShared ? "shared" : "company"}
              disabled={disabled}
              onChange={(event) =>
                update({ isShared: event.target.value === "shared" })
              }
              className="w-full rounded-control border border-line bg-surface px-3 py-2 text-body"
            >
              <option value="shared">Visible pour tous</option>
              <option value="company">Cette société uniquement</option>
            </select>
          </div>
        </div>
      </div>
      <div className="border-t border-line pt-5">
        <p className="mb-2 text-micro font-semibold uppercase tracking-wide text-muted">
          Notes internes
        </p>
        <Textarea aria-label="Cette note est pour usage interne seulement"
          rows={3}
          value={values.internalNotes}
          disabled={disabled}
          onChange={(event) => update({ internalNotes: event.target.value })}
          placeholder="Cette note est pour usage interne seulement."
        />
      </div>
    </div>
  );
}
