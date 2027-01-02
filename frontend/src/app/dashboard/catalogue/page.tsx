/**
 * Page Catalogue - liste des produits et accès à la création/édition.
 *
 * Le mode de vente (unité / mètre linéaire / dual) est dérivé de la
 * catégorie choisie - jamais saisissable manuellement.
 */
"use client";

import { useEffect, useMemo, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import Link from "next/link";
import { AlertTriangle, Archive, ArchiveRestore, CheckCircle2, Package, Pencil, Plus, Trash2, Undo2, Upload } from "lucide-react";
import { BarcodeScanner } from "@/components/catalogue/barcode-scanner";
import { apiClient, handleApiError } from "@/lib/api/client";
import { attachHidScanner } from "@/lib/hid-scanner";
import type { Product } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { EntityTable, type EntityColumn } from "@/components/ui/entity-table";
import { Switch } from "@/components/ui/switch";
import { ViewSwitcher } from "@/components/ui/view-switcher";
import { ImportScreen } from "@/components/shared/import-screen";
import { ExportButton } from "@/components/shared/export-button";
import { RowActions, type RowAction } from "@/components/shared/row-actions";
import { SocleBadge } from "@/components/shared/socle-badge";
import { useConfirm } from "@/components/ui/confirm";
import { usePermission } from "@/hooks/useAuth";
import {
  CATALOGUE_KEYS,
  useArchiveProduct,
  useDeleteProduct,
  useProducts,
  useProductsPage,
  useRestoreProductOverride,
  useUnits,
} from "@/hooks/useCatalogue";
import { canRestoreGroupVersion } from "@/lib/socle";
import { useStockLevels } from "@/hooks/useStock";
import { useRecordRemoval } from "@/hooks/useRecordRemoval";
import { useViewPreference } from "@/hooks/useViewPreference";
import { isArchived } from "@/lib/archive";
import { ProductThumb } from "@/components/catalogue/product-thumb";
import { NO_SORT, type SortState } from "@/lib/table";
import { cn, formatCurrency, formatNumber, lastRouteSegment } from "@/lib/utils";

const SALE_MODE_LABELS: Record<string, { label: string; cls: string }> = {
  unit: { label: "À l'unité", cls: "bg-subtle text-muted" },
  length: { label: "Au mètre (BAC)", cls: "bg-info-soft text-info" },
  dual: { label: "Unité + mètre", cls: "bg-primary-soft text-primary" },
};

const STORAGE_TYPE_BADGES: Record<string, { label: string; cls: string }> = {
  stockable: { label: "Produit stocké", cls: "bg-success-soft text-success" },
  on_demand: { label: "Production", cls: "bg-warning-soft text-warning" },
  hybrid: { label: "Stock + Production", cls: "bg-primary-soft text-primary" },
  service: { label: "Service", cls: "bg-subtle text-muted" },
};

/** Taille de page du tableau (identique aux autres listes paginées). */
const PAGE_SIZE = 20;

export default function CataloguePage() {
  const router = useRouter();
  const pathname = usePathname();
  // Sous-route « Scanner un produit » : la caméra s'ouvre dès l'arrivée.
  const autoScan = lastRouteSegment(pathname) === "scan";
  const { data: allProducts = [], isLoading } = useProducts();
  const [showArchived, setShowArchived] = useState(false);
  const products = useMemo(
    () => allProducts.filter((product) => isArchived(product) === showArchived),
    [allProducts, showArchived],
  );

  // Quantités en stock de TOUS les articles en une seule requête : permet
  // d'afficher une disponibilité réelle (et non estimée) sur chaque tuile.
  const { data: stockLevels = [] } = useStockLevels();
  const stockByProduct = useMemo(() => {
    const map = new Map<number, number>();
    for (const level of stockLevels) {
      map.set(
        level.product_id,
        (map.get(level.product_id) ?? 0) + Number(level.available ?? 0),
      );
    }
    return map;
  }, [stockLevels]);
  const [importOpen, setImportOpen] = useState(false);
  const [scanMsg, setScanMsg] = useState<string | null>(null);
  const { data: units = [] } = useUnits();
  const unitById = useMemo(
    () => new Map(units.map((unit) => [unit.id, unit])),
    [units],
  );

  // Actions de liste (modifier / supprimer) — mêmes règles que le reste de l'app.
  const confirm = useConfirm();
  const removal = useRecordRemoval();
  const can = usePermission();
  const canEdit = can("product:edit");
  const canDelete = can("product:delete");
  const deleteProduct = useDeleteProduct();
  const archiveProduct = useArchiveProduct();
  const restoreProduct = useRestoreProductOverride();

  /**
   * « Rétablir la version groupe » (D-06) : la personnalisation de cet
   * établissement est supprimée, l'article partagé redevient visible.
   */
  const handleRestore = async (product: Product) => {
    const { confirmed } = await confirm({
      title: `Rétablir la version groupe de « ${product.name} » ?`,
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
      await restoreProduct.mutateAsync(product.id);
    } catch (error: unknown) {
      const { message } = handleApiError(error);
      await confirm({
        title: "Rétablissement impossible",
        description: message,
        confirmLabel: "Fermer",
        hideCancelButton: true,
        tone: "warning",
      });
    }
  };

  const handleDelete = (product: Product) =>
    removal.remove({
      name: product.name,
      consequence: "Le produit et ses variantes seront définitivement supprimés.",
      remove: () => deleteProduct.mutateAsync(product.id),
      archive: () => archiveProduct.mutateAsync({ id: product.id, archived: true }),
    });

  /** Menu d'actions partagé par les cartes et le tableau. */
  const actionsFor = (product: Product): RowAction[] => [
    {
      key: "edit",
      label: "Modifier",
      icon: <Pencil className="h-4 w-4" />,
      hidden: !canEdit,
      onSelect: () => router.push(`/dashboard/catalogue/new?id=${product.id}`),
    },
    {
      // D-06 : uniquement sur un article personnalisé par l'établissement.
      key: "restore",
      label: "Rétablir la version groupe",
      icon: <Undo2 className="h-4 w-4" />,
      hidden: !canEdit || !canRestoreGroupVersion(product),
      onSelect: () => void handleRestore(product),
    },
    {
      key: "archive",
      label: "Archiver",
      icon: <Archive className="h-4 w-4" />,
      separatorBefore: true,
      hidden: !canDelete || isArchived(product),
      onSelect: () =>
        void removal.archive(product.name, () =>
          archiveProduct.mutateAsync({ id: product.id, archived: true }),
        ),
    },
    {
      key: "unarchive",
      label: "Désarchiver",
      icon: <ArchiveRestore className="h-4 w-4" />,
      separatorBefore: true,
      hidden: !canDelete || !isArchived(product),
      onSelect: () =>
        void removal.restore(() => archiveProduct.mutateAsync({ id: product.id, archived: false })),
    },
    {
      key: "delete",
      label: "Supprimer",
      icon: <Trash2 className="h-4 w-4" />,
      danger: true,
      hidden: !canDelete,
      onSelect: () => void handleDelete(product),
    },
  ];

  // Lecture complète (cartes) ou paginée (tableau) — lot L1-bis
  const [view, setView] = useViewPreference("catalogue");
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [sort, setSort] = useState<SortState>(NO_SORT);
  const [page, setPage] = useState(1);

  const { data: productPage, isLoading: isLoadingPage } = useProductsPage({
    page,
    pageSize: PAGE_SIZE,
    search: debouncedSearch,
    archived: showArchived,
    sort: sort.key,
    order: sort.direction,
    enabled: view === "table",
  });

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(search.trim());
      setPage(1);
    }, 300);
    return () => clearTimeout(timer);
  }, [search]);

  useEffect(() => {
    setPage(1);
  }, [sort.key, sort.direction, showArchived]);

  const rows = productPage?.items ?? [];
  const total = productPage?.total ?? 0;
  const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE));

  const columns: EntityColumn<Product>[] = [
    {
      key: "reference",
      header: "Référence",
      sortable: true,
      render: (product) => (
        <span className="tabular-nums text-small text-muted">{product.reference}</span>
      ),
    },
    {
      key: "name",
      header: "Produit",
      sortable: true,
      render: (product) => (
        <div className="flex items-center gap-2.5">
          <ProductThumb
            productId={product.id}
            imageKey={product.image_key}
            alt={product.name}
            className="h-9 w-9 rounded-control bg-subtle"
            iconClassName="h-4 w-4"
          />
          <div className="min-w-0">
            <p className="truncate text-body font-medium text-ink">{product.name}</p>
            {product.brand && (
              <p className="truncate text-tiny text-faint">{product.brand}</p>
            )}
          </div>
          <SocleBadge row={product} />
        </div>
      ),
    },
    {
      key: "sale_mode",
      header: "Vente",
      render: (product) => {
        const mode = SALE_MODE_LABELS[product.sale_mode ?? "unit"];
        return (
          <span className={cn("inline-flex rounded-chip px-2 py-0.5 text-micro font-medium", mode.cls)}>
            {mode.label}
          </span>
        );
      },
    },
    {
      key: "stock",
      header: "Stock",
      align: "right",
      render: (product) => {
        const qty = stockByProduct.get(product.id);
        if (qty === undefined) return <span className="text-faint">—</span>;
        return (
          <span
            className={cn(
              "tabular-nums",
              qty <= 0 ? "font-medium text-danger" : "text-ink",
            )}
          >
            {formatNumber(qty)}
          </span>
        );
      },
    },
    {
      key: "selling_price",
      header: "Prix de vente",
      align: "right",
      sortable: true,
      render: (product) => {
        const unit = product.sale_unit_id ? unitById.get(product.sale_unit_id) : undefined;
        return (
          <span className="tabular-nums text-ink">
            {product.sell_by_length
              ? `${formatCurrency(product.price_per_meter ?? 0)}/ml`
              : `${formatCurrency(product.selling_price ?? 0)}${
                  unit ? ` / ${unit.code.toLowerCase()}` : ""
                }`}
          </span>
        );
      },
    },
  ];

  const handleScanLookup = async (code: string) => {
    try {
      const res = await apiClient.get(
        `/catalogue/products/lookup?code=${encodeURIComponent(code)}`
      );
      if (res.data?.found && res.data.product) {
        router.push(`/dashboard/catalogue/${res.data.product.id}`);
      } else {
        setScanMsg(`Aucun produit pour le code « ${code} » - créez-le avec ce code-barres.`);
        setTimeout(() => setScanMsg(null), 6000);
      }
    } catch {
      setScanMsg("Erreur lors de la recherche du code.");
    }
  };

  // Scan AIDC (douchette USB / terminal) - marche sans focus sur un champ.
  useEffect(() => {
    return attachHidScanner(handleScanLookup);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-page font-semibold leading-tight text-ink">Catalogue</h1>
          <p className="text-body text-muted">
            Le mode de vente est défini par la catégorie
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <BarcodeScanner
            label="Scanner un produit"
            onScan={handleScanLookup}
            autoOpen={autoScan}
          />
          <label className="flex items-center gap-2 text-small text-muted">
            <Switch
              checked={showArchived}
              onCheckedChange={setShowArchived}
              label="Afficher les fiches archivées"
            />
            Archivés
          </label>
          <ViewSwitcher value={view} onChange={setView} />
          <ExportButton endpoint="/catalogue/products/export" fallbackName="produits" />
          <Button
            variant="outline"
            className="flex items-center gap-2"
            onClick={() => setImportOpen(true)}
          >
            <Upload className="h-4 w-4" />
            Importer
          </Button>
          <Link href="/dashboard/catalogue/new">
            <Button className="flex items-center gap-2">
              <Plus className="h-4 w-4" />
              Nouveau produit
            </Button>
          </Link>
        </div>
      </div>

      <ImportScreen
        open={importOpen}
        onClose={() => setImportOpen(false)}
        endpoint="/catalogue/products/import"
        title="Importer des produits"
        columnsHint="reference, nom, categorie, prix_achat, prix_vente, prix_ml, unite, vente_au_metre (oui/non), marque, code_barre"
        invalidateKeys={[CATALOGUE_KEYS.products]}
      />

      {scanMsg && (
        <div className="rounded-control bg-warning-soft p-3 text-body text-warning">{scanMsg}</div>
      )}

      {view === "table" ? (
        <EntityTable
          columns={columns}
          rows={rows}
          rowKey={(product) => product.id}
          loading={isLoadingPage}
          emptyLabel="Aucun produit ne correspond à cette recherche."
          onRowClick={(product) => router.push(`/dashboard/catalogue/${product.id}`)}
          rowActions={(product) => (
            <RowActions
              label={`Actions pour ${product.name}`}
              actions={actionsFor(product)}
            />
          )}
          sort={sort}
          onSortChange={setSort}
          search={search}
          onSearchChange={setSearch}
          searchPlaceholder="Rechercher une référence ou un nom…"
          page={page}
          pageCount={pageCount}
          total={total}
          onPageChange={setPage}
        />
      ) : isLoading ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {Array.from({ length: 8 }).map((_, i) => (
            <div key={i} className="h-[228px] animate-pulse rounded-card bg-subtle" />
          ))}
        </div>
      ) : products.length === 0 && showArchived ? (
        <EmptyState
          icon={Archive}
          title="Aucun produit archivé"
          className="rounded-card border border-line bg-surface"
        />
      ) : products.length === 0 ? (
        <EmptyState
          icon={Package}
          title="Aucun produit"
          description="Créez votre premier article ou importez votre catalogue existant."
          className="rounded-card border border-line bg-surface"
          action={
            <Link href="/dashboard/catalogue/new">
              <Button size="sm">Créer le premier produit</Button>
            </Link>
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
                        {products.map((p) => {
            const sm = SALE_MODE_LABELS[p.sale_mode ?? "unit"];
            const storage = STORAGE_TYPE_BADGES[p.storage_type];
            const qty = stockByProduct.get(p.id);
            const tracked = qty !== undefined;
            const out = tracked && qty <= 0;
            const unit = p.sale_unit_id ? unitById.get(p.sale_unit_id) : undefined;
            return (
              <div key={p.id} className="relative">
                {/* Actions rapides : modifer / supprimer, sans quitter la liste */}
                <div className="absolute right-1.5 top-1.5 z-10">
                  <RowActions
                    label={`Actions pour ${p.name}`}
                    actions={actionsFor(p)}
                  />
                </div>
                <button
                  type="button"
                  onClick={() => router.push(`/dashboard/catalogue/${p.id}`)}
                  className="flex h-full w-full flex-col gap-3 rounded-card border border-line bg-surface p-4 text-left transition-colors hover:border-primary/40"
                >
                  {/* Miniature + etat de disponibilite (stock reel) */}
                  <div className="flex items-start justify-between gap-2 pr-9">
                  <ProductThumb
                    productId={p.id}
                    imageKey={p.image_key}
                    alt={p.name}
                    className="h-14 w-14 rounded-control bg-subtle"
                  />
                  <span
                    className={cn(
                      "inline-flex shrink-0 items-center gap-1 rounded-chip px-2 py-0.5 text-micro font-medium",
                      !tracked
                        ? "bg-subtle text-muted"
                        : out
                          ? "bg-danger-soft text-danger"
                          : "bg-success-soft text-success",
                    )}
                  >
                    {!tracked ? (
                      "Stock non suivi"
                    ) : out ? (
                      <>
                        <AlertTriangle className="h-3 w-3" />
                        Rupture
                      </>
                    ) : (
                      <>
                        <CheckCircle2 className="h-3 w-3" />
                        Disponible
                      </>
                    )}
                  </span>
                </div>

                {/* Identification : reference, designation, badges */}
                <div className="min-w-0">
                  <p className="truncate text-micro uppercase tracking-wide text-faint">
                    {p.reference}
                  </p>
                  <p className="mt-0.5 line-clamp-2 text-body font-semibold leading-snug text-ink">
                    {p.name}
                  </p>
                  <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                    <span
                      className={cn(
                        "rounded-chip px-2 py-0.5 text-micro font-medium",
                        sm?.cls ?? "bg-subtle text-muted",
                      )}
                    >
                      {sm?.label ?? p.sale_mode}
                    </span>
                    {storage && (
                      <span
                        className={cn(
                          "rounded-chip px-2 py-0.5 text-micro font-medium",
                          storage.cls,
                        )}
                      >
                        {storage.label}
                      </span>
                    )}
                    {p.variants_count ? (
                      <span className="rounded-chip bg-primary-soft px-2 py-0.5 text-micro font-medium text-primary">
                        {p.variants_count} variante
                        {p.variants_count > 1 ? "s" : ""}
                      </span>
                    ) : null}
                    <SocleBadge row={p} />
                  </div>
                </div>

                {/* Prix + quantite en stock */}
                <div className="mt-auto flex items-end justify-between gap-3 border-t border-line pt-3">
                  <div>
                    <p className="text-micro uppercase tracking-[0.08em] text-muted">
                      Prix
                    </p>
                    <p className="text-title font-semibold tabular-nums text-ink">
                      {p.sell_by_length
                        ? `${formatCurrency(p.price_per_meter ?? 0)}/ml`
                        : `${formatCurrency(p.selling_price ?? 0)}${
                            unit ? ` / ${unit.code.toLowerCase()}` : ""
                          }`}
                    </p>
                  </div>
                  <div className="text-right">
                    <p className="text-micro uppercase tracking-[0.08em] text-muted">
                      En stock
                    </p>
                    <p
                      className={cn(
                        "text-title font-semibold tabular-nums",
                        out ? "text-danger" : "text-ink",
                      )}
                    >
                      {tracked ? formatNumber(qty) : "-"}
                    </p>
                  </div>
                </div>
                </button>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
