"use client";

import { useState } from "react";
import { ImageIcon, X } from "lucide-react";
import { Input } from "@/components/ui/input";
import { NumberInput } from "@/components/ui/number-input";
import { Textarea } from "@/components/ui/textarea";
import { Switch } from "@/components/ui/switch";
import { HelpTip } from "@/components/ui/help-tip";
import { ProductThumb } from "@/components/catalogue/product-thumb";
import { ProductMultiSelect } from "@/components/catalogue/product-form/product-multi-select";
import { TagsInput } from "@/components/catalogue/product-form/tags-input";
import type { FlatCategory } from "@/components/catalogue/product-form/general-tab";
import type { ProductFormValues } from "@/lib/product-form";

function CategoryPicker({
  categories,
  selected,
  onChange,
  disabled,
}: {
  categories: FlatCategory[];
  selected: number[];
  onChange: (ids: number[]) => void;
  disabled?: boolean;
}) {
  const [pick, setPick] = useState("");
  const available = categories.filter((category) => !selected.includes(category.id));

  return (
    <div className="flex flex-wrap items-center gap-1.5">
      {selected.map((id) => {
        const category = categories.find((item) => item.id === id);
        return (
          <span
            key={id}
            className="inline-flex items-center gap-1 rounded-chip bg-subtle px-2 py-0.5 text-small text-ink"
          >
            {category?.name ?? `Catégorie ${id}`}
            {!disabled && (
              <button
                type="button"
                className="text-faint hover:text-danger"
                title="Retirer"
                onClick={() => onChange(selected.filter((value) => value !== id))}
              >
                <X className="h-3 w-3" />
              </button>
            )}
          </span>
        );
      })}
      {!disabled && available.length > 0 && (
        <select
          value={pick}
          onChange={(event) => {
            const value = Number(event.target.value);
            if (value) onChange([...selected, value]);
            setPick("");
          }}
          className="h-8 rounded-control border border-line bg-surface px-2 text-small text-muted"
        >
          <option value="">+ Catégorie</option>
          {available.map((category) => (
            <option key={category.id} value={category.id}>
              {category.name}
            </option>
          ))}
        </select>
      )}
    </div>
  );
}

export function SalesTab({
  values,
  update,
  categories,
  productId,
  existingImageKey,
  disabled,
}: {
  values: ProductFormValues;
  update: (patch: Partial<ProductFormValues>) => void;
  categories: FlatCategory[];
  productId: number | null;
  existingImageKey: string | null;
  disabled?: boolean;
}) {
  const relatedOf = (type: string) =>
    values.related
      .filter((item) => item.relationType === type)
      .map((item) => ({ id: item.id, name: item.name }));

  const setRelated = (
    type: string,
    selected: { id: number; name: string }[],
  ) => {
    const others = values.related.filter((item) => item.relationType !== type);
    update({
      related: [
        ...others,
        ...selected.map((item) => ({
          id: item.id,
          name: item.name,
          relationType: type,
        })),
      ],
    });
  };

  return (
    <div className="space-y-8">
      <div className="grid grid-cols-1 gap-8 lg:grid-cols-2">
        <div className="space-y-5">
          <p className="text-micro font-semibold uppercase tracking-wide text-muted">
            Ventes incitatives &amp; croisées
          </p>

          <div>
            <div className="mb-1 flex items-center gap-1.5">
              <span className="text-body font-medium text-muted">Conditionnements</span>
              <HelpTip label="Pack, lot, palette… utilisé lors de la vente." />
            </div>
            <Input aria-label="Conditionnements"
              value={values.packaging}
              disabled={disabled}
              placeholder="Ex : Pack de 6, Palette, Lot…"
              onChange={(event) => update({ packaging: event.target.value })}
            />
          </div>

          <div>
            <div className="mb-1 flex items-center gap-1.5">
              <span className="text-body font-medium text-muted">Produits optionnels</span>
              <HelpTip label="À recommander lors de l'ajout au panier ou d'un devis." />
            </div>
            <ProductMultiSelect
              value={relatedOf("optional")}
              onChange={(selected) => setRelated("optional", selected)}
              excludeId={productId ?? undefined}
              placeholder="À recommander lors de l'ajout au panier ou d'un devis"
              disabled={disabled}
            />
          </div>

          <div>
            <div className="mb-1 flex items-center gap-1.5">
              <span className="text-body font-medium text-muted">Produits accessoires</span>
              <HelpTip label="Accessoires suggérés dans le panier eCommerce." />
            </div>
            <ProductMultiSelect
              value={relatedOf("accessory")}
              onChange={(selected) => setRelated("accessory", selected)}
              excludeId={productId ?? undefined}
              placeholder="Accessoires suggérés dans le panier eCommerce"
              disabled={disabled}
            />
          </div>

          <div>
            <div className="mb-1 flex items-center gap-1.5">
              <span className="text-body font-medium text-muted">Produits alternatifs</span>
              <HelpTip label="Affiché en bas des pages produits." />
            </div>
            <ProductMultiSelect
              value={relatedOf("alternative")}
              onChange={(selected) => setRelated("alternative", selected)}
              excludeId={productId ?? undefined}
              placeholder="Affiché en bas des pages produits"
              disabled={disabled}
            />
          </div>
        </div>

        <div className="space-y-5">
          <p className="text-micro font-semibold uppercase tracking-wide text-muted">
            Boutique e-commerce
          </p>

          <div>
            <span className="mb-1 block text-body font-medium text-muted">Étiquettes</span>
            <TagsInput
              value={values.tags}
              onChange={(tags) => update({ tags })}
              placeholder="Ajouter une étiquette…"
              disabled={disabled}
            />
          </div>

          <div className="flex items-center justify-between gap-4">
            <span className="flex items-center gap-1.5 text-body font-medium text-muted">
              Est publié
              <HelpTip label="Sans effet sur le site GEA : les produits affichés se choisissent dans la console du site, page Catalogue." />
            </span>
            <Switch
              checked={values.isPublished}
              onCheckedChange={(checked) => update({ isPublished: checked })}
              disabled={disabled}
              label="Est publié"
            />
          </div>

          <div>
            <div className="mb-1 flex items-center gap-1.5">
              <span className="text-body font-medium text-muted">Séquence du site web</span>
              <HelpTip label="Sans effet sur le site GEA : l'ordre se règle dans la console du site, page Catalogue." />
            </div>
            <NumberInput aria-label="Séquence du site web"
              min={0}
              value={values.websiteSequence ?? 0}
              disabled={disabled}
              onChange={(value) =>
                update({ websiteSequence: value > 0 ? value : null })
              }
              className="w-40"
            />
          </div>

          <div>
            <div className="mb-1 flex items-center gap-1.5">
              <span className="text-body font-medium text-muted">Catégories</span>
              <HelpTip label="Catégories de navigation de la boutique en ligne." />
            </div>
            <CategoryPicker
              categories={categories}
              selected={values.ecommerceCategoryIds}
              onChange={(ids) => update({ ecommerceCategoryIds: ids })}
              disabled={disabled}
            />
          </div>

          <div>
            <span className="mb-1 block text-body font-medium text-muted">Ruban</span>
            <Input aria-label="Ruban"
              value={values.ribbon}
              disabled={disabled}
              placeholder="Ex : Nouveau, Promo…"
              onChange={(event) => update({ ribbon: event.target.value })}
            />
          </div>
        </div>
      </div>

      <div>
        <p className="text-micro font-semibold uppercase tracking-wide text-muted">
          Média e-commerce
        </p>
        <div className="mt-2 flex items-center gap-3 rounded-card border border-dashed border-line p-3">
          {productId && existingImageKey && !values.imageRemoved ? (
            <ProductThumb
              productId={productId}
              imageKey={existingImageKey}
              className="h-16 w-16 rounded-control bg-subtle"
              iconClassName="h-5 w-5"
            />
          ) : (
            <div className="flex h-16 w-16 items-center justify-center rounded-control bg-subtle text-faint">
              <ImageIcon className="h-6 w-6" />
            </div>
          )}
          <div>
            <p className="text-body font-medium text-ink">Image principale</p>
            <p className="text-small text-muted">
              Modifiable dans l&apos;en-tête du produit. La même image sert à la
              fiche et à la boutique en ligne.
            </p>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-8 border-t border-line pt-6 lg:grid-cols-2">
        <div>
          <p className="mb-2 text-micro font-semibold uppercase tracking-wide text-muted">
            Description e-commerce
          </p>
          <Textarea aria-label="Image principale"
            rows={5}
            value={values.ecommerceDescription}
            disabled={disabled}
            onChange={(event) =>
              update({ ecommerceDescription: event.target.value })
            }
            placeholder="Une description détaillée et formatée pour promouvoir votre produit sur cette page."
          />
        </div>
        <div>
          <p className="mb-2 text-micro font-semibold uppercase tracking-wide text-muted">
            Description du devis
          </p>
          <Textarea aria-label="Cette note est ajoutée aux commandes et aux factures"
            rows={5}
            value={values.quoteDescription}
            disabled={disabled}
            onChange={(event) => update({ quoteDescription: event.target.value })}
            placeholder="Cette note est ajoutée aux commandes et aux factures."
          />
        </div>
      </div>
    </div>
  );
}
