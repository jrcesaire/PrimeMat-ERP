"use client";

import { Star } from "lucide-react";
import { HelpTip } from "@/components/ui/help-tip";
import { ProductImageField } from "@/components/catalogue/product-image-field";
import type { ProductFormValues } from "@/lib/product-form";

/** En-tête commun : nom, image principale et cases de portée. */
export function ProductFormHeader({
  values,
  update,
  productId,
  existingImageKey,
  disabled,
  onFileChange,
  onRemoveImage,
}: {
  values: ProductFormValues;
  update: (patch: Partial<ProductFormValues>) => void;
  productId: number | null;
  existingImageKey: string | null;
  disabled?: boolean;
  onFileChange: (file: File | null) => void;
  onRemoveImage: () => void;
}) {
  const scopes = [
    {
      key: "enableSales" as const,
      label: "Ventes",
      help: "Active les onglets Ventes et Prix.",
    },
    {
      key: "enablePos" as const,
      label: "Point de Vente",
      help: "Rend le produit disponible au comptoir (POS).",
    },
    {
      key: "enableSubscriptions" as const,
      label: "Abonnements",
      help: "Autorise la vente récurrente de ce produit.",
    },
    {
      key: "enablePurchases" as const,
      label: "Achats",
      help: "Active les onglets Achats et Inventaire.",
    },
  ];

  return (
    <div className="flex flex-col gap-4 border-b border-line pb-5 sm:flex-row sm:items-start sm:justify-between">
      <div className="min-w-0 flex-1">
        <p className="text-micro font-medium uppercase tracking-wide text-muted">Produit</p>
        <div className="mt-1 flex items-center gap-2 border-b border-line pb-2">
          <Star className="h-5 w-5 shrink-0 text-faint" aria-hidden />
          <input
            value={values.name}
            disabled={disabled}
            onChange={(event) => update({ name: event.target.value })}
            placeholder="par ex. Cheeseburger"
            className="w-full bg-transparent text-heading font-semibold text-ink outline-none placeholder:text-faint disabled:opacity-60"
            aria-label="Nom du produit"
          />
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-2 text-body text-ink">
          {scopes.map((scope) => (
            <label key={scope.key} className="flex items-center gap-1.5">
              <input
                type="checkbox"
                checked={values[scope.key]}
                disabled={disabled}
                onChange={(event) => update({ [scope.key]: event.target.checked })}
                className="h-4 w-4 rounded border-line accent-primary"
              />
              <span>{scope.label}</span>
              <HelpTip label={scope.help} />
            </label>
          ))}
        </div>
      </div>

      <ProductImageField
        file={values.imageFile}
        existingKey={existingImageKey}
        productId={productId}
        removed={values.imageRemoved}
        disabled={disabled}
        onFileChange={onFileChange}
        onRemove={onRemoveImage}
      />
    </div>
  );
}
