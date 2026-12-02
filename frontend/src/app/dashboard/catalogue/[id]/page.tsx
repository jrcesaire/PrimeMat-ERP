/**
 * Détail d'un produit — lecture + lien d'édition.
 */
"use client";
import { RowsSkeleton } from "@/components/ui/skeleton";

import Link from "next/link";
import { use } from "react";
import { useRouter } from "next/navigation";
import { ArrowLeft, Pencil, Undo2 } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm";
import { SocleBadge } from "@/components/shared/socle-badge";
import {
  useProduct,
  useCategoryTree,
  useProductAttributes,
  useRestoreProductOverride,
  useUnits,
} from "@/hooks/useCatalogue";
import { canRestoreGroupVersion } from "@/lib/socle";
import { VariantsSection } from "@/components/catalogue/variants-section";
import { ProductThumb } from "@/components/catalogue/product-thumb";
import { formatCurrency } from "@/lib/utils";

interface FlatCategory {
  id: number;
  name: string;
  saleMode: string;
  depth: number;
}

function flattenTree(
  nodes: { id: number; name: string; resolved_sale_mode?: string; sale_mode?: string; children?: unknown[] }[],
  depth = 0,
  out: FlatCategory[] = []
): FlatCategory[] {
  for (const n of nodes ?? []) {
    out.push({
      id: n.id,
      name: n.name,
      saleMode: n.resolved_sale_mode ?? n.sale_mode ?? "unit",
      depth,
    });
    if (n.children?.length)
      flattenTree(
        n.children as typeof nodes,
        depth + 1,
        out
      );
  }
  return out;
}

const MODE_LABELS: Record<string, { label: string; cls: string }> = {
  unit: { label: "À l'unité", cls: "bg-subtle text-muted" },
  length: { label: "Au mètre (BAC)", cls: "bg-info-soft text-info" },
  dual: { label: "Unité + mètre", cls: "bg-primary-soft text-primary" },
};

const STORAGE_TYPE_BADGES: Record<string, { label: string; cls: string }> = {
  stockable: { label: "En stock", cls: "bg-success-soft text-success" },
  on_demand: { label: "Production", cls: "bg-warning-soft text-warning" },
  hybrid: { label: "Stock + Production", cls: "bg-primary-soft text-primary" },
  service: { label: "Service", cls: "bg-subtle text-muted" },
};

export default function ProductDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id: idParam } = use(params);
  const id = Number(idParam) || 0;
  const router = useRouter();
  const confirm = useConfirm();
  const restoreProduct = useRestoreProductOverride();

  /**
   * « Rétablir la version groupe » (D-06) : la surcharge locale est supprimée,
   * donc son identifiant n'existe plus — on revient à la liste, qui réaffiche
   * l'article du groupe.
   */
  const handleRestore = async (name: string) => {
    const { confirmed } = await confirm({
      title: `Rétablir la version groupe de « ${name} » ?`,
      description:
        "Votre personnalisation sera définitivement supprimée : cet " +
        "établissement reverra l'article du groupe. Les autres sites ne sont " +
        "pas concernés.",
      confirmLabel: "Rétablir",
      cancelLabel: "Annuler",
      tone: "warning",
    });
    if (!confirmed) return;
    try {
      await restoreProduct.mutateAsync(id);
      router.push("/dashboard/catalogue");
    } catch {
      await confirm({
        title: "Rétablissement impossible",
        description: "Réessayez ou contactez un administrateur.",
        confirmLabel: "Fermer",
        hideCancelButton: true,
        tone: "warning",
      });
    }
  };
  const { data: product, isLoading } = useProduct(id);
  const { data: tree = [] } = useCategoryTree();
  const { data: attributes = [] } = useProductAttributes(id);
  const { data: units = [] } = useUnits();

  if (isLoading)
    return <RowsSkeleton />;
  if (!product)
    return (
      <p className="p-6 text-body text-muted">
        Produit introuvable (ou accès refusé).
      </p>
    );

  const cats = flattenTree(tree as never as { id: number; name: string; children?: unknown[] }[]);
  const category = cats.find((c) => c.id === product.category_id);
  const mode = MODE_LABELS[product.sale_mode] ?? MODE_LABELS.unit;
  const saleUnit = units.find((unit) => unit.id === product.sale_unit_id);

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex items-start gap-4">
          <ProductThumb
            productId={product.id}
            imageKey={product.image_key}
            alt={product.name}
            className="h-24 w-24 rounded-card border border-line bg-subtle sm:h-28 sm:w-28"
            iconClassName="h-8 w-8"
          />
        <div>
          <Link href="/dashboard/catalogue" className="text-body text-muted hover:text-primary">
            <ArrowLeft className="mr-1 inline h-4 w-4" /> Retour au catalogue
          </Link>
          <h1 className="mt-1 text-page font-semibold leading-tight text-ink">{product.name}</h1>
          <SocleBadge row={product} className="mt-1" />
          <p className="text-body text-muted">
            {product.reference}
            {category ? ` · ${category.name}` : ""}
          </p>
        </div>
        </div>
        <Link href={`/dashboard/catalogue/new?id=${product.id}`}>
          <Button variant="outline" className="flex items-center gap-2">
            <Pencil className="h-4 w-4" /> Modifier
          </Button>
        </Link>
      </div>

      {canRestoreGroupVersion(product) && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-control bg-primary-soft p-3 text-body text-primary">
          <span>
            Version personnalisée pour votre établissement. Les autres sites
            voient toujours l&apos;article du groupe.
          </span>
          <Button
            variant="outline"
            size="sm"
            onClick={() => void handleRestore(product.name)}
            disabled={restoreProduct.isPending}
          >
            <Undo2 className="mr-1 h-4 w-4" />
            Rétablir la version groupe
          </Button>
        </div>
      )}

      <Card className="grid grid-cols-2 gap-6 p-4 sm:grid-cols-3">
        <div>
          <p className="text-small text-muted">Mode de vente</p>
          <span className={`inline-flex rounded-full px-2.5 py-0.5 text-small font-medium ${mode.cls}`}>
            {mode.label}
          </span>
        </div>
        <div>
          <p className="text-small text-muted">Type</p>
          {(() => {
            const b = STORAGE_TYPE_BADGES[product.storage_type] ?? STORAGE_TYPE_BADGES.stockable;
            return (
              <span className={`inline-flex rounded-full px-2.5 py-0.5 text-small font-medium ${b.cls}`}>
                {b.label}
              </span>
            );
          })()}
        </div>
        <div>
          <p className="text-small text-muted">Statut</p>
          <p className="text-body font-medium text-ink">
            {product.status === "active" ? "Actif" : product.status}
          </p>
        </div>
        <div>
          <p className="text-small text-muted">Code-barres</p>
          <p className="text-body font-medium text-ink">
            {product.barcode ?? "—"}
          </p>
        </div>
      </Card>

      <Card className="grid grid-cols-1 gap-6 p-4 sm:grid-cols-3">
        <div>
          <p className="text-small text-muted">
            Prix de vente unitaire{saleUnit ? ` (par ${saleUnit.name.toLowerCase()})` : ""}
          </p>
          <p className="text-title font-bold text-ink">
            {product.selling_price != null && product.selling_price > 0
              ? formatCurrency(product.selling_price)
              : "—"}
          </p>
        </div>
        <div>
          <p className="text-small text-muted">Prix au mètre linéaire</p>
          <p className="text-title font-bold text-ink">
            {product.price_per_meter != null && product.price_per_meter > 0
              ? formatCurrency(product.price_per_meter)
              : "—"}
          </p>
        </div>
        <div>
          <p className="text-small text-muted">
            {product.sale_mode === "dual" ? "Longueur standard pièce" : "Longueur standard"}
          </p>
          <p className="text-title font-bold text-ink">
            {product.unit_length != null ? `${product.unit_length} m` : "—"}
          </p>
        </div>
      </Card>

      {attributes.length > 0 && (
        <Card className="p-4">
          <p className="text-small text-muted">Attributs déclarés</p>
          <div className="mt-2 space-y-2">
            {attributes.map((attribute) => (
              <div key={attribute.property_id} className="flex flex-wrap items-center gap-2">
                <span className="text-body font-medium text-ink">{attribute.name}</span>
                {attribute.values.length === 0 ? (
                  <span className="text-small text-faint">Aucune valeur</span>
                ) : (
                  attribute.values.map((value) => (
                    <span
                      key={value.id}
                      className="rounded-chip bg-subtle px-2 py-0.5 text-small text-ink"
                    >
                      {value.value}
                    </span>
                  ))
                )}
              </div>
            ))}
          </div>
        </Card>
      )}

      <VariantsSection
        productId={product.id}
        productPrice={product.selling_price ?? null}
      />

      {product.description && (
        <Card className="p-4">
          <p className="text-small text-muted">Description</p>
          <p className="mt-1 text-body text-muted">{product.description}</p>
        </Card>
      )}
    </div>
  );
}