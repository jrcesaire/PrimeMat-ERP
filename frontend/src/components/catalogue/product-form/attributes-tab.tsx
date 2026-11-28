"use client";

import Link from "next/link";
import { ProductAttributesEditor } from "@/components/catalogue/product-attributes-editor";
import type { ProductFormValues } from "@/lib/product-form";

/** Onglet « Attributs & Variantes » : axes déclarés sur ce produit. */
export function AttributesTab({
  values,
  update,
  productId,
  disabled,
}: {
  values: ProductFormValues;
  update: (patch: Partial<ProductFormValues>) => void;
  productId: number | null;
  disabled?: boolean;
}) {
  return (
    <div className="space-y-4">
      <ProductAttributesEditor
        value={values.attributes}
        onChange={(attributes) => update({ attributes })}
        disabled={disabled}
      />

      <p className="border-t border-line pt-3 text-small text-muted">
        <strong className="font-semibold text-ink">Avertissement :</strong>{" "}
        l&apos;ajout ou la suppression des attributs supprimera ou recréera des
        variantes existantes et entraînera la perte de leurs éventuelles
        personnalisations.
      </p>

      {productId ? (
        <Link
          href={`/dashboard/catalogue/${productId}`}
          className="inline-block text-small font-medium text-primary hover:underline"
        >
          Générer les variantes sur la fiche produit →
        </Link>
      ) : (
        <p className="text-small text-faint">
          Les variantes pourront être générées après le premier enregistrement.
        </p>
      )}
    </div>
  );
}
