/**
 * Formulaire produit par onglets — création et édition.
 *
 * Un seul état contrôlé (`ProductFormValues`) alimente les six onglets ; la
 * sauvegarde envoie le produit et ses collections en une requête, puis
 * téléverse l'image principale.
 */
"use client";

import { Suspense, useEffect, useMemo, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Button } from "@/components/ui/button";
import { Tabs } from "@/components/ui/tabs";
import {
  useCategoryTree,
  useCreateProduct,
  useDeleteProductImage,
  useProduct,
  useProductAttributes,
  useProductPriceLines,
  useProductRelated,
  useProductSuppliers,
  useProductTaxes,
  useTaxes,
  useUnits,
  useUpdateProduct,
  useUploadProductImage,
} from "@/hooks/useCatalogue";
import { useSalespersons } from "@/hooks/useUsers";
import { useSuppliers } from "@/hooks/useCRM";
import { useWarehouses } from "@/hooks/useStock";
import { draftFromAttribute } from "@/lib/catalogue";
import {
  buildProductPayload,
  emptyProductForm,
  formValuesFromProduct,
  TAB_LABELS,
  visibleTabs,
  type ProductFormTab,
  type ProductFormValues,
} from "@/lib/product-form";
import { ProductFormHeader } from "@/components/catalogue/product-form/product-form-header";
import { GeneralTab, type FlatCategory } from "@/components/catalogue/product-form/general-tab";
import { AttributesTab } from "@/components/catalogue/product-form/attributes-tab";
import { SalesTab } from "@/components/catalogue/product-form/sales-tab";
import { PricesTab } from "@/components/catalogue/product-form/prices-tab";
import { PurchasesTab } from "@/components/catalogue/product-form/purchases-tab";
import { InventoryTab } from "@/components/catalogue/product-form/inventory-tab";

function flattenTree(
  nodes: {
    id: number;
    name: string;
    resolved_sale_mode?: string;
    sale_mode?: string;
    children?: unknown[];
  }[],
  depth = 0,
  out: FlatCategory[] = [],
): FlatCategory[] {
  for (const node of nodes ?? []) {
    out.push({
      id: node.id,
      name: node.name,
      depth,
      saleMode: node.resolved_sale_mode ?? node.sale_mode ?? "unit",
    });
    if (node.children?.length) {
      flattenTree(node.children as typeof nodes, depth + 1, out);
    }
  }
  return out;
}

function detailOf(error: unknown): string | null {
  const detail = (error as { response?: { data?: { detail?: string } } })?.response
    ?.data?.detail;
  return typeof detail === "string" ? detail : null;
}

export function ProductFormScreen() {
  return (
    <Suspense fallback={null}>
      <ProductFormScreenInner />
    </Suspense>
  );
}

function ProductFormScreenInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const editId = Number(searchParams.get("id")) || null;
  const isEdit = Boolean(editId);

  const createProduct = useCreateProduct();
  const updateProduct = useUpdateProduct();
  const uploadImage = useUploadProductImage();
  const deleteImage = useDeleteProductImage();

  const { data: existing } = useProduct(editId ?? 0);
  const { data: tree = [] } = useCategoryTree();
  const { data: units = [] } = useUnits();
  const { data: taxes = [] } = useTaxes();
  const { data: warehouses = [] } = useWarehouses();
  const { data: suppliers = [] } = useSuppliers();
  const { data: users = [] } = useSalespersons();

  const { data: existingAttributes = [], isFetched: attributesFetched } =
    useProductAttributes(editId ?? null);
  const { data: existingTaxes = [], isFetched: taxesFetched } =
    useProductTaxes(editId ?? null);
  const { data: existingRelated = [], isFetched: relatedFetched } =
    useProductRelated(editId ?? null);
  const { data: existingPrices = [], isFetched: pricesFetched } =
    useProductPriceLines(editId ?? null);
  const { data: existingSuppliers = [], isFetched: suppliersFetched } =
    useProductSuppliers(editId ?? null);

  const [values, setValues] = useState<ProductFormValues>(() => emptyProductForm());
  const [tab, setTab] = useState<ProductFormTab>("general");
  const [savedId, setSavedId] = useState<number | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [collectionsLoaded, setCollectionsLoaded] = useState(false);
  const [error, setError] = useState<string | null>(null);

  /**
   * Création : chaque fiche part d'un formulaire réellement vierge.
   *
   * Sans cette remise à zéro, l'état du formulaire (attributs/propriétés, taxes,
   * fournisseurs, prix…) pouvait survivre d'un produit à l'autre — le nouveau
   * produit héritait alors des propriétés du précédent.
   */
  useEffect(() => {
    if (isEdit) return;
    setValues(emptyProductForm());
    setSavedId(null);
    setLoaded(false);
    setCollectionsLoaded(false);
    setError(null);
    setTab("general");
  }, [isEdit, editId]);

  /**
   * Retour arrière / restauration depuis le cache du navigateur (bfcache) :
   * le formulaire de création repart vierge. Sans cela, revenir sur « Nouveau
   * produit » réaffichait le nom et **les propriétés** du produit précédent.
   */
  useEffect(() => {
    if (isEdit) return;
    const reset = () => {
      setValues(emptyProductForm());
      setSavedId(null);
      setError(null);
      setTab("general");
    };
    window.addEventListener("pageshow", reset);
    window.addEventListener("popstate", reset);
    return () => {
      window.removeEventListener("pageshow", reset);
      window.removeEventListener("popstate", reset);
    };
  }, [isEdit]);

  const update = (patch: Partial<ProductFormValues>) =>
    setValues((current) => ({ ...current, ...patch }));

  // Pré-remplissage de la fiche
  useEffect(() => {
    if (!existing || loaded) return;
    setLoaded(true);
    setValues((current) => ({ ...current, ...formValuesFromProduct(existing) }));
  }, [existing, loaded]);

  // Pré-remplissage des collections (taxes, liés, prix, fournisseurs, attributs)
  useEffect(() => {
    if (!isEdit || collectionsLoaded) return;
    const flags = [
      attributesFetched,
      taxesFetched,
      relatedFetched,
      pricesFetched,
      suppliersFetched,
    ];
    if (flags.some((flag) => !flag)) return;
    setValues((current) => ({
      ...current,
      attributes: existingAttributes.map(draftFromAttribute),
      taxesSale: existingTaxes
        .filter((line) => line.tax_type === "sale")
        .map((line) => line.tax_id),
      taxesPurchase: existingTaxes
        .filter((line) => line.tax_type === "purchase")
        .map((line) => line.tax_id),
      related: existingRelated.map((line) => ({
        id: line.related_product_id,
        name: line.related_name ?? `Produit #${line.related_product_id}`,
        relationType: line.relation_type,
      })),
      priceLines: existingPrices.map((line) => ({
        label: line.label,
        price: line.price,
        minQuantity: line.min_quantity,
      })),
      suppliers: existingSuppliers.map((line) => ({
        supplierId: line.supplier_id,
        quantity: line.quantity,
        unitId: line.unit_id,
        purchasePrice: line.purchase_price,
        leadTimeDays: line.lead_time_days,
        isPrimary: line.is_primary,
      })),
    }));
    setCollectionsLoaded(true);
  }, [
    isEdit,
    collectionsLoaded,
    attributesFetched,
    taxesFetched,
    relatedFetched,
    pricesFetched,
    suppliersFetched,
    existingAttributes,
    existingTaxes,
    existingRelated,
    existingPrices,
    existingSuppliers,
  ]);

  const categories = useMemo(
    () =>
      flattenTree(
        tree as never as { id: number; name: string; children?: unknown[] }[],
      ),
    [tree],
  );
  const selectedCategory =
    categories.find((category) => category.id === values.categoryId) ?? null;
  const saleMode = (selectedCategory?.saleMode ?? "unit") as
    | "unit"
    | "length"
    | "dual";

  const tabs = visibleTabs(values);
  const tabKeys = tabs.join(",");
  useEffect(() => {
    if (!tabs.includes(tab)) setTab("general");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tabKeys, tab]);

  const pending =
    createProduct.isPending ||
    updateProduct.isPending ||
    uploadImage.isPending ||
    deleteImage.isPending;
  const targetId = editId ?? savedId;

  const handleSave = async () => {
    setError(null);
    if (!values.name.trim()) {
      setError("Le nom du produit est obligatoire.");
      return;
    }
    if (!values.categoryId) {
      setError("Choisissez une catégorie.");
      return;
    }
    if (isEdit && (!loaded || !collectionsLoaded)) {
      setError("Chargement du produit en cours, réessayez dans un instant.");
      return;
    }

    const payload = buildProductPayload(values, saleMode);
    try {
      const product = isEdit
        ? await updateProduct.mutateAsync({
            id: editId as number,
            data: payload,
          })
        : await createProduct.mutateAsync(payload);
      if (!isEdit) setSavedId(product.id);

      try {
        if (values.imageFile) {
          await uploadImage.mutateAsync({
            productId: product.id,
            file: values.imageFile,
          });
        } else if (
          values.imageRemoved &&
          (product.image_key || existing?.image_key)
        ) {
          await deleteImage.mutateAsync(product.id);
        }
      } catch (imageError: unknown) {
        setError(
          "Le produit est enregistré, mais l'image n'a pas pu être traitée : " +
            (detailOf(imageError) ?? "réessayez depuis la fiche."),
        );
        router.replace(`/dashboard/catalogue/new?id=${product.id}`);
        return;
      }

      router.push(`/dashboard/catalogue/${product.id}`);
    } catch (err: unknown) {
      setError(
        detailOf(err) ??
          `Erreur lors de ${isEdit ? "la modification" : "la création"}.`,
      );
    }
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div>
        <h1 className="text-page font-semibold leading-tight text-ink">
          {isEdit ? "Modifier le produit" : "Nouveau produit"}
        </h1>
        <p className="text-body text-muted">
          Le mode de vente est défini par la catégorie.
        </p>
      </div>

      {error && (
        <div className="rounded-control bg-danger-soft p-3 text-body text-danger">{error}</div>
      )}

      <ProductFormHeader
        values={values}
        update={update}
        productId={targetId}
        existingImageKey={existing?.image_key ?? null}
        disabled={pending}
        onFileChange={(file) =>
          update({ imageFile: file, ...(file ? { imageRemoved: false } : {}) })
        }
        onRemoveImage={() => update({ imageFile: null, imageRemoved: true })}
      />

      <Tabs
        value={tab}
        onChange={(next) => setTab(next)}
        items={tabs.map((key) => ({ key, label: TAB_LABELS[key] }))}
      />

      <div className="pt-2">
        {tab === "general" && (
          <GeneralTab
            values={values}
            update={update}
            categories={categories}
            units={units}
            taxes={taxes}
            reference={existing?.reference}
            disabled={pending}
            saleMode={saleMode}
          />
        )}

        {tab === "attributes" && (
          <AttributesTab
            values={values}
            update={update}
            productId={targetId}
            disabled={pending}
          />
        )}

        {tab === "sales" && (
          <SalesTab
            values={values}
            update={update}
            categories={categories}
            productId={targetId}
            existingImageKey={existing?.image_key ?? null}
            disabled={pending}
          />
        )}

        {tab === "prices" && (
          <PricesTab values={values} update={update} disabled={pending} />
        )}

        {tab === "purchases" && (
          <PurchasesTab
            values={values}
            update={update}
            suppliers={suppliers}
            units={units}
            disabled={pending}
          />
        )}

        {tab === "inventory" && (
          <InventoryTab
            values={values}
            update={update}
            warehouses={warehouses}
            users={users}
            disabled={pending}
          />
        )}
      </div>

      <div className="flex flex-wrap items-center gap-2 border-t border-line pt-4">
        <Button onClick={handleSave} disabled={pending}>
          {pending
            ? "Enregistrement…"
            : isEdit || savedId
              ? "Enregistrer les modifications"
              : "Créer le produit"}
        </Button>
        <Button
          variant="outline"
          onClick={() => router.push("/dashboard/catalogue")}
          disabled={pending}
        >
          Annuler
        </Button>
        <p className="ml-auto text-small text-faint">
          Les onglets visibles dépendent des cases Ventes / Achats de l&apos;en-tête.
        </p>
      </div>
    </div>
  );
}

