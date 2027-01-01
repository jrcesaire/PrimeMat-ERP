/**
 * Page Achats — demandes d'achat (DA), bons de commande (BC),
 * réceptions (BR), factures fournisseur, fournisseurs et suggestions.
 *
 * Workflow : DA (draft → submitted → approved → converted) → BC
 * (draft → pending → confirmed → received) → BR (draft → validated)
 * → facture (draft → posted → paid, rapprochement 3 voies).
 */
"use client";
import { findSocleRow } from "@/lib/socle";
import { NumberInput } from "@/components/ui/number-input";
import { RowsSkeleton } from "@/components/ui/skeleton";

import { useEffect, useState } from "react";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { EntityTable, type EntityColumn } from "@/components/ui/entity-table";
import { RowActions } from "@/components/shared/row-actions";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { useConfirm, confirmDeleteOptions } from "@/components/ui/confirm";
import { usePermission } from "@/hooks/useAuth";
import { useConfirmedOrders } from "@/hooks/useSales";
import { useProducts } from "@/hooks/useCatalogue";
import { ProductPicker } from "@/components/sales/product-picker";
import { Edit, Trash2, Printer, CheckCircle2, X, ChevronRight, History } from "lucide-react";
import {
  useSuppliers,
  useSuppliersPage,
  useDeleteSupplier,
  useRateSupplier,
  useSupplierSuggestions,
  usePriceSuggestions,
  usePurchaseRequestsPage,
  usePurchaseRequest,
  useCreatePurchaseRequest,
  useSubmitPurchaseRequest,
  useApprovePurchaseRequest,
  useRejectPurchaseRequest,
  useDeletePurchaseRequest,
  useConvertRequestToOrder,
  usePurchaseOrders,
  usePurchaseOrdersPage,
  usePurchaseOrder,
  useCreatePurchaseOrder,
  useSubmitPurchaseOrder,
  useConfirmPurchaseOrder,
  useCancelPurchaseOrder,
  usePurchaseOrderLines,
  usePurchaseReceptionsPage,
  useCreatePurchaseReception,
  useValidatePurchaseReception,
  useSupplierInvoicesPage,
  useCreateSupplierInvoice,
  useMatchSupplierInvoice,
  usePostSupplierInvoice,
  usePaySupplierInvoice,
} from "@/hooks/usePurchases";
import { PurchaseOrderPdfScreen } from "@/components/purchases/purchase-order-pdf-screen";
import { PartnerFormScreen } from "@/components/crm/partner-form-screen";
import { Field } from "@/components/ui/field";
import { FormDialog } from "@/components/ui/form-dialog";
import { Input } from "@/components/ui/input";
import { Notice } from "@/components/ui/notice";
import { Select } from "@/components/ui/select";
import { Plus } from "lucide-react";
import { useWarehouses } from "@/hooks/useStock";
import { formatCurrency, formatDate, lastRouteSegment, StatusBadge } from "@/lib/utils";
import { usePathname } from "next/navigation";
import { NO_SORT, type SortState } from "@/lib/table";
import type {
  MatchingResult,
  Product,
  PurchaseOrder,
  PurchaseReception,
  PurchaseRequest,
  Supplier,
  SupplierInvoice,
} from "@/lib/types";

/** Taille de page des listes d'achats (alignée sur les autres listes). */
const PURCHASE_PAGE_SIZE = 20;

export type Tab =
  | "demandes"
  | "commandes"
  | "receptions"
  | "factures"
  | "fournisseurs"
  | "suggestions"
  | "besoins";

const TABS: { key: Tab; label: string }[] = [
  { key: "demandes", label: "Demandes (DA)" },
  { key: "commandes", label: "Bons de commande" },
  { key: "receptions", label: "Réceptions (BR)" },
  { key: "factures", label: "Factures fournisseur" },
  { key: "fournisseurs", label: "Fournisseurs" },
  { key: "suggestions", label: "Suggestions" },
  { key: "besoins", label: "Besoins (ventes)" },
];

const PRIORITY_LABELS: Record<string, { label: string; className: string }> = {
  low: { label: "Basse", className: "bg-subtle text-muted" },
  normal: { label: "Normale", className: "bg-info-soft text-info" },
  high: { label: "Haute", className: "bg-warning-soft text-warning" },
  urgent: { label: "Urgente", className: "bg-danger-soft text-danger" },
};

type LineDraft = {
  product_id: number | null;
  product_name: string | null;
  description: string;
  quantity: string;
  unit: string;
  price: string;
};

const EMPTY_LINE: LineDraft = {
  product_id: null,
  product_name: null,
  description: "",
  quantity: "1",
  unit: "u",
  price: "",
};

/** Message d'erreur backend (FastAPI detail) ou libellé par défaut. */
function errMsg(err: unknown, fallback: string): string {
  const detail = (err as { response?: { data?: { detail?: unknown } } })
    ?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d) => (d as { msg?: string })?.msg ?? JSON.stringify(d))
      .join(" — ");
  }
  return fallback;
}

/** Éditeur de lignes partagé (DA, BC, facture). */
function LineEditor({
  lines,
  setLines,
  priceLabel,
  products,
}: {
  lines: LineDraft[];
  setLines: (lines: LineDraft[]) => void;
  priceLabel: string;
  products?: Product[];
}) {
  const update = (i: number, patch: Partial<LineDraft>) => {
    setLines(lines.map((l, idx) => (idx === i ? { ...l, ...patch } : l)));
  };

  const pickProduct = (i: number, product: Product | null) => {
    update(i, {
      product_id: product?.id ?? null,
      product_name: product?.name ?? null,
      description: product?.name ?? "",
    });
  };

  return (
    <div className="space-y-2">
      {lines.map((l, i) => (
        <div key={i} className="flex flex-wrap items-center gap-2">
          <ProductPicker
            value={l.product_id}
            products={products ?? []}
            onChange={(productId, product) => pickProduct(i, product)}
            allowCreate
          />
          <NumberInput aria-label="Quantité"
            className="w-20 rounded-control border border-line px-2 py-2 text-right text-body"
            min="0"
            step="any"
            title="Quantité"
            value={l.quantity}
            onChange={(v, raw) => update(i, { quantity: (raw === "" ? "" : String(v)) })}
          />
          <Input aria-label="Unité"
            className="w-20 px-2"
            placeholder="Unité"
            title="Unité"
            value={l.unit}
            onChange={(e) => update(i, { unit: e.target.value })}
          />
          <NumberInput aria-label="Prix unitaire"
            className="w-32 rounded-control border border-line px-2 py-2 text-right text-body"
            min="0"
            step="any"
            title={priceLabel}
            placeholder={priceLabel}
            value={l.price}
            onChange={(v, raw) => update(i, { price: (raw === "" ? "" : String(v)) })}
          />
          <Button
            type="button"
            variant="outline"
            className="px-2 py-1 text-small"
            aria-label={`Retirer la ligne ${i + 1}`}
            onClick={() => setLines(lines.filter((_, idx) => idx !== i))}
            disabled={lines.length === 1}
          >
            ✕
          </Button>
        </div>
      ))}
      <Button
        type="button"
        variant="outline"
        className="px-3 py-1 text-small"
        onClick={() => setLines([...lines, { ...EMPTY_LINE }])}
      >
        + Ligne
      </Button>
    </div>
  );
}

/** Sous-route → onglet : /dashboard/purchases/commandes ouvre les bons de commande. */
function tabFromPath(pathname: string | null): Tab {
  const segment = lastRouteSegment(pathname);
  const match = TABS.find((t) => t.key === segment);
  return match ? match.key : "demandes";
}

export default function PurchasesPage() {
  const pathname = usePathname();
  const [tab, setTab] = useState<Tab>(tabFromPath(pathname));

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-page font-semibold leading-tight text-ink">Achats</h1>
        <p className="text-body text-muted">
          Demandes d&apos;achat, bons de commande, réceptions et factures
          fournisseur
        </p>
      </div>

      <div className="flex flex-wrap gap-1 border-b border-line">
        {TABS.map((t) => (
          <button
            key={t.key}
            onClick={() => setTab(t.key)}
            className={`px-4 py-2 text-body font-medium transition-colors ${
              tab === t.key
                ? "border-b-2 border-primary text-ink"
                : "text-muted hover:text-ink"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === "demandes" && (
        <RequestsTab onConverted={() => setTab("commandes")} />
      )}
      {tab === "commandes" && <OrdersTab />}
      {tab === "receptions" && <ReceptionsTab />}
      {tab === "factures" && <InvoicesTab />}
      {tab === "fournisseurs" && <SuppliersTab />}
      {tab === "suggestions" && <SuggestionsTab />}
      {tab === "besoins" && <NeedsTab />}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Onglet : Demandes d'achat (DA)
// ---------------------------------------------------------------------------
async function runAction(
  fn: () => Promise<unknown>,
  fallback: string,
  setError: (msg: string | null) => void,
) {
  setError(null);
  try {
    await fn();
  } catch (err) {
    setError(errMsg(err, fallback));
  }
}

function RequestsTab({ onConverted }: { onConverted: () => void }) {
  // Liste paginée (lot L1) : tri et pagination côté serveur
  const [sort, setSort] = useState<SortState>(NO_SORT);
  const [page, setPage] = useState(1);

  const { data: requestPage, isLoading: isLoadingRequests } = usePurchaseRequestsPage(
    {
      page,
      pageSize: PURCHASE_PAGE_SIZE,
      sort: sort.key,
      order: sort.direction,
    },
  );

  useEffect(() => {
    setPage(1);
  }, [sort.key, sort.direction]);

  const requestRows = requestPage?.items ?? [];
  const total = requestPage?.total ?? 0;
  const pageCount = Math.max(1, Math.ceil(total / PURCHASE_PAGE_SIZE));

  const requestColumns: EntityColumn<PurchaseRequest>[] = [
    {
      key: "number",
      header: "N°",
      sortable: true,
      render: (request) => <span className="font-medium text-ink">{request.number}</span>,
    },
    {
      key: "request_date",
      header: "Date",
      sortable: true,
      render: (request) => (
        <span className="whitespace-nowrap">{formatDate(request.request_date)}</span>
      ),
    },
    {
      key: "supplier",
      header: "Fournisseur",
      render: (request) => supplierName(request.supplier_id),
    },
    {
      key: "priority",
      header: "Priorité",
      sortable: true,
      render: (request) => {
        const priority = PRIORITY_LABELS[request.priority] ?? {
          label: request.priority,
          className: "bg-subtle text-muted",
        };
        return (
          <span
            className={`inline-flex rounded-chip px-2 py-0.5 text-micro font-medium ${priority.className}`}
          >
            {priority.label}
          </span>
        );
      },
    },
    {
      key: "lines",
      header: "Lignes",
      align: "right",
      render: (request) => (
        <span className="tabular-nums">{request.lines?.length ?? 0}</span>
      ),
    },
    {
      key: "estimated_total",
      header: "Estimé",
      align: "right",
      render: (request) => (
        <span className="tabular-nums text-ink">
          {formatCurrency(request.estimated_total)}
        </span>
      ),
    },
    {
      key: "status",
      header: "Statut",
      sortable: true,
      render: (request) => <StatusBadge status={request.status} />,
    },
  ];

  const { data: suppliers = [] } = useSuppliers();
  const { data: products = [] } = useProducts();
  const create = useCreatePurchaseRequest();
  const submit = useSubmitPurchaseRequest();
  const approve = useApprovePurchaseRequest();
  const reject = useRejectPurchaseRequest();
  const remove = useDeletePurchaseRequest();
  const convert = useConvertRequestToOrder();
  const can = usePermission();
  const confirm = useConfirm();

  const [error, setError] = useState<string | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [supplierId, setSupplierId] = useState("");
  const [priority, setPriority] = useState("normal");
  const [neededBy, setNeededBy] = useState("");
  const [lines, setLines] = useState<LineDraft[]>([{ ...EMPTY_LINE }]);
  const [detailId, setDetailId] = useState<number | null>(null);
  const [rejectId, setRejectId] = useState<number | null>(null);
  const [rejectReason, setRejectReason] = useState("");

  const supplierName = (id: number | null) =>
    id == null ? "—" : (findSocleRow(suppliers, id)?.name ?? `#${id}`);

  const resetForm = () => {
    setSupplierId("");
    setPriority("normal");
    setNeededBy("");
    setLines([{ ...EMPTY_LINE }]);
  };

  const handleCreate = () =>
    runAction(
      async () => {
        const payloadLines = lines
          .map((l) => ({
            description: l.description.trim(),
            quantity: Number(l.quantity) || 0,
            unit: l.unit.trim() || "u",
            estimated_unit_price: Number(l.price) || 0,
          }))
          .filter((l) => l.description.length > 0);
        if (payloadLines.length === 0) {
          setError("Ajoutez au moins une ligne avec une désignation.");
          return;
        }
        await create.mutateAsync({
          supplier_id: supplierId ? Number(supplierId) : null,
          priority,
          needed_by: neededBy || null,
          lines: payloadLines,
        });
        resetForm();
        setFormOpen(false);
      },
      "Création de la demande impossible",
      setError,
    );

  const handleReject = (requestId: number) =>
    runAction(
      async () => {
        if (!rejectReason.trim()) {
          setError("Indiquez un motif de rejet.");
          return;
        }
        await reject.mutateAsync({ id: requestId, reason: rejectReason.trim() });
        setRejectId(null);
        setRejectReason("");
      },
      "Rejet impossible",
      setError,
    );

  const handleDelete = async (number: string, requestId: number) => {
    const { confirmed } = await confirm(
      confirmDeleteOptions(
        `${number} — Seule une demande rejetée peut être supprimée.`,
      ),
    );
    if (!confirmed) return;
    await runAction(
      () => remove.mutateAsync(requestId),
      "Suppression impossible",
      setError,
    );
  };

  // Le détail est chargé par son identifiant : la liste étant paginée, la
  // demande ouverte peut ne pas figurer dans la page courante.
  const { data: detail } = usePurchaseRequest(detailId);

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <p className="text-body text-muted">
          {total} demande(s) — workflow soumission / approbation
        </p>
        {can("purchase_request:edit") && (
          <Button onClick={() => setFormOpen(true)} variant="outline">
            + Nouvelle demande
          </Button>
        )}
      </div>

      {error && !formOpen && <Notice tone="danger">{error}</Notice>}

      {/* Formulaire de création — popup (pas de liste en dessous) */}
      <FormDialog
        open={formOpen}
        onOpenChange={(open) => {
          setFormOpen(open);
          if (!open) resetForm();
        }}
        title="Nouvelle demande d'achat"
        description="Sélectionnez un fournisseur, une priorité et les articles souhaités."
        size="lg"
        error={error}
        pending={create.isPending}
        submitLabel="Créer la demande"
        submitOnEnter={false}
        onSubmit={handleCreate}
      >
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <Field label="Fournisseur">
            {({ id }) => (
              <Select
                id={id}
                value={supplierId}
                onChange={(e) => setSupplierId(e.target.value)}
              >
                <option value="">— Fournisseur (recommandé) —</option>
                {suppliers
                  .filter((s) => s.is_active)
                  .map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
              </Select>
            )}
          </Field>
          <Field label="Priorité">
            {({ id }) => (
              <Select
                id={id}
                value={priority}
                onChange={(e) => setPriority(e.target.value)}
              >
                <option value="low">Priorité basse</option>
                <option value="normal">Priorité normale</option>
                <option value="high">Priorité haute</option>
                <option value="urgent">Urgente</option>
              </Select>
            )}
          </Field>
          <Field label="Date souhaitée">
            {({ id }) => (
              <Input
                id={id}
                type="date"
                value={neededBy}
                onChange={(e) => setNeededBy(e.target.value)}
              />
            )}
          </Field>
        </div>
        <LineEditor
          lines={lines}
          setLines={setLines}
          priceLabel="Prix estimé"
          products={products}
        />
      </FormDialog>

      <EntityTable
        columns={requestColumns}
        rows={requestRows}
        rowKey={(request) => request.id}
        loading={isLoadingRequests}
        emptyLabel="Aucune demande d'achat."
        onRowClick={(request) => setDetailId(request.id)}
        sort={sort}
        onSortChange={setSort}
        page={page}
        pageCount={pageCount}
        total={total}
        onPageChange={setPage}
        rowActions={(request) => (
          <RowActions
            actions={[
              {
                key: "submit",
                label: "Soumettre",
                icon: <ChevronRight className="h-4 w-4" />,
                onSelect: () =>
                  runAction(
                    () => submit.mutateAsync(request.id),
                    "Soumission impossible",
                    setError,
                  ),
                hidden: request.status !== "draft" || !can("purchase_request:edit"),
              },
              {
                key: "approve",
                label: "Approuver",
                icon: <CheckCircle2 className="h-4 w-4" />,
                onSelect: () =>
                  runAction(
                    () => approve.mutateAsync(request.id),
                    "Approbation impossible",
                    setError,
                  ),
                hidden:
                  request.status !== "submitted" || !can("purchase_request:approve"),
              },
              {
                key: "reject",
                label: "Rejeter",
                icon: <X className="h-4 w-4" />,
                onSelect: () => {
                  setRejectReason("");
                  setRejectId(request.id);
                },
                hidden:
                  request.status !== "submitted" || !can("purchase_request:approve"),
                danger: true,
              },
              {
                key: "convert",
                label: "Convertir en bon de commande",
                icon: <ChevronRight className="h-4 w-4" />,
                onSelect: () =>
                  runAction(
                    async () => {
                      await convert.mutateAsync(request.id);
                      onConverted();
                    },
                    "Conversion impossible",
                    setError,
                  ),
                hidden: request.status !== "approved" || !can("purchase_order:edit"),
                separatorBefore: true,
              },
              {
                key: "delete",
                label: "Supprimer",
                icon: <Trash2 className="h-4 w-4" />,
                onSelect: () => handleDelete(request.number, request.id),
                hidden:
                  request.status !== "rejected" || !can("purchase_request:delete"),
                danger: true,
              },
            ]}
          />
        )}
      />

      {/* Rejet : le motif se saisit dans une boîte de dialogue dédiée au lieu
          d'un champ inséré dans la cellule d'actions. */}
      <Dialog
        open={rejectId !== null}
        onOpenChange={(open) => !open && setRejectId(null)}
      >
        <DialogContent className="sm:max-w-[420px]">
          <DialogHeader>
            <DialogTitle>Rejeter la demande</DialogTitle>
            <DialogDescription>
              Le motif est conservé sur la demande et visible par le demandeur.
            </DialogDescription>
          </DialogHeader>
          <input aria-label="Motif du rejet"
            className="w-full rounded-control border border-line px-3 py-2 text-body"
            placeholder="Motif du rejet"
            value={rejectReason}
            onChange={(e) => setRejectReason(e.target.value)}
          />
          <div className="flex justify-end gap-2">
            <Button
              onClick={() => rejectId !== null && handleReject(rejectId)}
              disabled={reject.isPending || !rejectReason.trim()}
            >
              {reject.isPending ? "Enregistrement…" : "Rejeter la demande"}
            </Button>
          </div>
        </DialogContent>
      </Dialog>

      {/* Détail d'une DA (popup) */}
      {detailId && detail && (
        <Dialog open={detailId !== null} onOpenChange={(open) => setDetailId(open ? detailId : null)}>
          <DialogContent className="sm:max-w-[720px]">
            <DialogHeader>
              <DialogTitle>Demande d&#39;achat {detail.number}</DialogTitle>
            </DialogHeader>
            <div className="p-4 space-y-4">
              <div className="grid grid-cols-2 gap-4 text-body">
                <div className="flex flex-col gap-1">
                  <span className="text-muted text-micro uppercase tracking-[0.06em]">Fournisseur</span>
                  <p>{supplierName(detail.supplier_id)}</p>
                </div>
                <div className="flex flex-col gap-1">
                  <span className="text-muted text-micro uppercase tracking-[0.06em]">Date</span>
                  <p>{formatDate(detail.request_date)}</p>
                </div>
                <div className="flex flex-col gap-1">
                  <span className="text-muted text-micro uppercase tracking-[0.06em]">Priorité</span>
                  <p>{PRIORITY_LABELS[detail.priority]?.label ?? detail.priority}</p>
                </div>
                <div className="flex flex-col gap-1">
                  <span className="text-muted text-micro uppercase tracking-[0.06em]">Statut</span>
                  <StatusBadge status={detail.status} />
                </div>
                <div className="flex flex-col gap-1">
                  <span className="text-muted text-micro uppercase tracking-[0.06em]">Total estimé</span>
                  <p className="text-right font-medium">{formatCurrency(detail.estimated_total)}</p>
                </div>
                {detail.needed_by && (
                  <div className="flex flex-col gap-1">
                    <span className="text-muted text-micro uppercase tracking-[0.06em]">Besoin avant le</span>
                    <p>{formatDate(detail.needed_by)}</p>
                  </div>
                )}
              </div>
              <div>
                <span className="text-muted text-micro uppercase tracking-[0.06em] block mb-1">Lignes</span>
                <table className="w-full text-body border border-line">
                  <thead className="border-b border-line bg-subtle">
                    <tr>
                      <th className="px-3 py-2 text-left text-micro font-semibold uppercase text-muted">Produit</th>
                      <th className="px-3 py-2 text-right text-micro font-semibold uppercase text-muted">Qté</th>
                      <th className="px-3 py-2 text-right text-micro font-semibold uppercase text-muted">Prix unit.</th>
                      <th className="px-3 py-2 text-right text-micro font-semibold uppercase text-muted">Total</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line">
                    {(detail.lines ?? []).map((l) => (
                      <tr key={l.id ?? l.description} className="text-body">
                        <td className="px-3 py-2">{l.description}</td>
                        <td className="px-3 py-2 text-right">{l.quantity}</td>
                        <td className="px-3 py-2 text-right">{formatCurrency(l.estimated_unit_price)}</td>
                        <td className="px-3 py-2 text-right">{formatCurrency((Number(l.quantity) || 0) * (Number(l.estimated_unit_price) || 0))}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {detail.status === "rejected" && detail.rejection_reason && (
                <div className="rounded-control bg-danger-soft p-3 text-body text-danger">
                  <span className="font-semibold text-micro uppercase tracking-[0.06em] block mb-1">Motif du rejet</span>
                  {detail.rejection_reason}
                </div>
              )}
            </div>
            <DialogFooter>
              <Button type="button" onClick={() => setDetailId(null)}>
                Fermer
              </Button>
              {detail.status === "draft" && can("purchase_request:edit") && (
                <Button onClick={() => runAction(() => submit.mutateAsync(detail.id), "Soumission impossible", setError)}>
                  Confirmer
                </Button>
              )}
              {detail.status === "submitted" && can("purchase_request:approve") && (
                <>
                  <Button onClick={() => runAction(() => approve.mutateAsync(detail.id), "Approbation impossible", setError)}>
                    Confirmer
                  </Button>
                  <Button type="button" variant="outline" onClick={() => { setRejectId(detail.id); setRejectReason(""); }}>
                    Rejeter
                  </Button>
                </>
              )}
              {detail.status === "approved" && can("purchase_order:edit") && (
                <Button onClick={() => runAction(async () => { await convert.mutateAsync(detail.id); onConverted(); }, "Conversion impossible", setError)}>
                  Convertir en BC
                </Button>
              )}
              {detail.status === "rejected" && can("purchase_request:delete") && (
                <Button type="button" variant="outline" onClick={() => handleDelete(detail.number, detail.id)}>
                  Supprimer
                </Button>
              )}
            </DialogFooter>
          </DialogContent>
        </Dialog>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Onglet : Bons de commande (BC)
// ---------------------------------------------------------------------------
function OrdersTab() {
  // Liste paginée (lot L1) : tri et pagination côté serveur
  const [sort, setSort] = useState<SortState>(NO_SORT);
  const [page, setPage] = useState(1);

  const { data: orderPage, isLoading: isLoadingOrders } = usePurchaseOrdersPage({
    page,
    pageSize: PURCHASE_PAGE_SIZE,
    sort: sort.key,
    order: sort.direction,
  });

  useEffect(() => {
    setPage(1);
  }, [sort.key, sort.direction]);

  const orderRows = orderPage?.items ?? [];
  const total = orderPage?.total ?? 0;
  const pageCount = Math.max(1, Math.ceil(total / PURCHASE_PAGE_SIZE));

  const orderColumns: EntityColumn<PurchaseOrder>[] = [
    {
      key: "number",
      header: "N°",
      sortable: true,
      render: (order) => (
        <span className="whitespace-nowrap">
          <span className="font-medium text-ink">{order.number}</span>
          {order.origin_request_id && (
            <span className="ml-1 text-tiny text-faint">(DA #{order.origin_request_id})</span>
          )}
          {order.origin_quote_reference && (
            <span className="block text-tiny text-muted">
              Devis {order.origin_quote_reference}
            </span>
          )}
        </span>
      ),
    },
    {
      key: "supplier",
      header: "Fournisseur",
      render: (order) => supplierName(order.supplier_id),
    },
    {
      key: "order_date",
      header: "Date",
      sortable: true,
      render: (order) => <span className="whitespace-nowrap">{formatDate(order.order_date)}</span>,
    },
    {
      key: "expected_date",
      header: "Prévu le",
      sortable: true,
      render: (order) => <span className="whitespace-nowrap">{formatDate(order.expected_date)}</span>,
    },
    {
      key: "lines",
      header: "Lignes",
      align: "right",
      render: (order) => {
        const received = (order.lines ?? []).some((line) => line.quantity_received > 0);
        return (
          <span className="tabular-nums">
            {order.lines?.length ?? 0}
            {received && <span className="ml-1 text-tiny text-success">reçu</span>}
          </span>
        );
      },
    },
    {
      key: "amount_total",
      header: "Total TTC",
      align: "right",
      sortable: true,
      render: (order) => (
        <span className="tabular-nums text-ink">{formatCurrency(order.amount_total)}</span>
      ),
    },
    {
      key: "status",
      header: "Statut",
      sortable: true,
      render: (order) => <StatusBadge status={order.status} />,
    },
  ];
  const { data: suppliers = [] } = useSuppliers();
  const { data: products = [] } = useProducts();
  const create = useCreatePurchaseOrder();
  const submit = useSubmitPurchaseOrder();
  const confirmOrder = useConfirmPurchaseOrder();
  const cancelOrder = useCancelPurchaseOrder();
  const can = usePermission();
  const confirm = useConfirm();

  const [error, setError] = useState<string | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [supplierId, setSupplierId] = useState("");
  const [expectedDate, setExpectedDate] = useState("");
  const [lines, setLines] = useState<LineDraft[]>([{ ...EMPTY_LINE }]);
  const [detailId, setDetailId] = useState<number | null>(null);

  const [pdfOrder, setPdfOrder] = useState<PurchaseOrder | null>(null);

  const { data: detail } = usePurchaseOrder(detailId);

  const supplierName = (id: number | null) =>
    id === null
      ? "À répartir"
      : (findSocleRow(suppliers, id)?.name ?? `#${id}`);

  const resetForm = () => {
    setSupplierId("");
    setExpectedDate("");
    setLines([{ ...EMPTY_LINE }]);
  };

  const handleCreate = () =>
    runAction(
      async () => {
        const payloadLines = lines
          .map((l) => ({
            description: l.description.trim(),
            quantity: Number(l.quantity) || 0,
            unit: l.unit.trim() || "u",
            unit_price: Number(l.price) || 0,
          }))
          .filter((l) => l.description.length > 0);
        if (payloadLines.length === 0) {
          setError("Ajoutez au moins une ligne avec une désignation.");
          return;
        }
        if (!supplierId) {
          setError("Choisissez un fournisseur.");
          return;
        }
        await create.mutateAsync({
          supplier_id: Number(supplierId),
          expected_date: expectedDate || null,
          lines: payloadLines,
        });
        resetForm();
        setFormOpen(false);
      },
      "Création du bon de commande impossible",
      setError,
    );

  const handleCancel = async (number: string, orderId: number) => {
    const { confirmed } = await confirm(
      confirmDeleteOptions(`${number} — Annuler ce bon de commande ?`),
    );
    if (!confirmed) return;
    await runAction(
      () => cancelOrder.mutateAsync(orderId),
      "Annulation impossible",
      setError,
    );
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <p className="text-body text-muted">
          {total} bon(aux) de commande — les DA approuvées se convertissent
          depuis l&apos;onglet Demandes
        </p>
        {can("purchase_order:edit") && (
          <Button
            onClick={() => {
              resetForm();
              setFormOpen(true);
            }}
            variant="outline"
          >
            + Nouvelle commande
          </Button>
        )}
      </div>

      {error && !formOpen && <Notice tone="danger">{error}</Notice>}

      {/* Formulaire de création en pop-up (Dialog) */}
      <FormDialog
        open={formOpen}
        onOpenChange={(open) => {
          setFormOpen(open);
          if (!open) resetForm();
        }}
        title="Nouveau bon de commande"
        description="Choisissez le fournisseur, puis les articles commandés."
        size="lg"
        error={error}
        pending={create.isPending}
        submitLabel="Créer le bon de commande"
        submitOnEnter={false}
        onSubmit={handleCreate}
      >
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field label="Fournisseur" required>
            {({ id }) => (
              <Select
                id={id}
                value={supplierId}
                onChange={(e) => setSupplierId(e.target.value)}
              >
                <option value="">— Fournisseur —</option>
                {suppliers
                  .filter((s) => s.is_active)
                  .map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
              </Select>
            )}
          </Field>
          <Field label="Livraison prévue">
            {({ id }) => (
              <Input
                id={id}
                type="date"
                value={expectedDate}
                onChange={(e) => setExpectedDate(e.target.value)}
              />
            )}
          </Field>
        </div>
        <LineEditor
          lines={lines}
          setLines={setLines}
          priceLabel="Prix unitaire"
          products={products}
        />
      </FormDialog>

      <EntityTable
        columns={orderColumns}
        rows={orderRows}
        rowKey={(order) => order.id}
        loading={isLoadingOrders}
        emptyLabel="Aucun bon de commande."
        onRowClick={(order) => setDetailId(order.id)}
        sort={sort}
        onSortChange={setSort}
        page={page}
        pageCount={pageCount}
        total={total}
        onPageChange={setPage}
        rowActions={(order) => (
          <RowActions
            actions={[
              {
                key: "submit",
                label: "Soumettre",
                icon: <ChevronRight className="h-4 w-4" />,
                onSelect: () =>
                  runAction(
                    () => submit.mutateAsync(order.id),
                    "Soumission impossible",
                    setError,
                  ),
                hidden: order.status !== "draft" || !can("purchase_order:edit"),
              },
              {
                key: "confirm",
                label: "Confirmer",
                icon: <CheckCircle2 className="h-4 w-4" />,
                onSelect: () =>
                  runAction(
                    () => confirmOrder.mutateAsync(order.id),
                    "Confirmation impossible",
                    setError,
                  ),
                hidden: order.status !== "pending" || !can("purchase_order:confirm"),
              },
              {
                key: "cancel",
                label: "Annuler",
                icon: <X className="h-4 w-4" />,
                onSelect: () => handleCancel(order.number, order.id),
                hidden:
                  !["draft", "pending"].includes(order.status) ||
                  !can("purchase_order:cancel"),
                danger: true,
              },
              {
                key: "pdf",
                label: "Télécharger le PDF",
                icon: <Printer className="h-4 w-4" />,
                onSelect: () => setPdfOrder(order),
                separatorBefore: true,
              },
            ]}
          />
        )}
      />
      {pdfOrder && (
        <PurchaseOrderPdfScreen order={pdfOrder} onClose={() => setPdfOrder(null)} />
      )}

      {/* Détail d'un BC (pop-up) */}
      {detailId && detail && (
        <Dialog
          open={detailId !== null}
          onOpenChange={(open) => setDetailId(open ? detailId : null)}
        >
          <DialogContent className="sm:max-w-[720px]">
            <DialogHeader>
              <DialogTitle>Bon de commande {detail.number}</DialogTitle>
            </DialogHeader>
            <div className="p-4 space-y-4">
              <div className="grid grid-cols-2 gap-4 text-body">
                <div className="flex flex-col gap-1">
                  <span className="text-muted text-micro uppercase tracking-[0.06em]">
                    Fournisseur
                  </span>
                  <p>{supplierName(detail.supplier_id)}</p>
                </div>
                {detail.origin_quote_reference && (
                  <div className="flex flex-col gap-1">
                    <span className="text-muted text-micro uppercase tracking-[0.06em]">
                      Devis d&apos;origine (interne)
                    </span>
                    <p>{detail.origin_quote_reference}</p>
                  </div>
                )}
                <div className="flex flex-col gap-1">
                  <span className="text-muted text-micro uppercase tracking-[0.06em]">
                    Date commande
                  </span>
                  <p>{formatDate(detail.order_date)}</p>
                </div>
                <div className="flex flex-col gap-1">
                  <span className="text-muted text-micro uppercase tracking-[0.06em]">
                    Prévu le
                  </span>
                  <p>{formatDate(detail.expected_date)}</p>
                </div>
                <div className="flex flex-col gap-1">
                  <span className="text-muted text-micro uppercase tracking-[0.06em]">
                    Statut
                  </span>
                  <StatusBadge status={detail.status} />
                </div>
                <div className="flex flex-col gap-1">
                  <span className="text-muted text-micro uppercase tracking-[0.06em]">
                    Total HT
                  </span>
                  <p className="text-right font-medium">
                    {formatCurrency(detail.amount_untaxed)}
                  </p>
                </div>
                <div className="flex flex-col gap-1">
                  <span className="text-muted text-micro uppercase tracking-[0.06em]">
                    Total TTC
                  </span>
                  <p className="text-right font-medium">
                    {formatCurrency(detail.amount_total)}
                  </p>
                </div>
              </div>
              {detail.notes && (
                <div className="flex flex-col gap-1">
                  <span className="text-muted text-micro uppercase tracking-[0.06em]">Notes</span>
                  <p>{detail.notes}</p>
                </div>
              )}
              <div>
                <span className="text-muted text-micro uppercase tracking-[0.06em] block mb-1">
                  Lignes
                </span>
                <table className="w-full text-body border border-line">
                  <thead className="border-b border-line bg-subtle">
                    <tr>
                      <th className="px-3 py-2 text-left text-micro font-semibold uppercase text-muted">
                        Produit
                      </th>
                      <th className="px-3 py-2 text-right text-micro font-semibold uppercase text-muted">
                        Qté
                      </th>
                      <th className="px-3 py-2 text-right text-micro font-semibold uppercase text-muted">
                        Qté reçue
                      </th>
                      <th className="px-3 py-2 text-right text-micro font-semibold uppercase text-muted">
                        Prix unit.
                      </th>
                      <th className="px-3 py-2 text-right text-micro font-semibold uppercase text-muted">
                        Total
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line">
                    {(detail.lines ?? []).map((l) => (
                      <tr key={l.id} className="text-body">
                        <td className="px-3 py-2">{l.description}</td>
                        <td className="px-3 py-2 text-right">{l.quantity}</td>
                        <td className="px-3 py-2 text-right">
                          {l.quantity_received}
                        </td>
                        <td className="px-3 py-2 text-right">
                          {formatCurrency(l.unit_price)}
                        </td>
                        <td className="px-3 py-2 text-right">
                          {formatCurrency(l.total)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
            <DialogFooter>
              <Button type="button" onClick={() => setDetailId(null)}>
                Fermer
              </Button>
              {detail.status === "draft" && can("purchase_order:edit") && (
                <>
                  <Button
                    onClick={() => {
                      setDetailId(null);
                      runAction(
                        () => submit.mutateAsync(detail.id),
                        "Soumission impossible",
                        setError,
                      );
                    }}
                  >
                    Soumettre
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    onClick={(e) => {
                      e.stopPropagation();
                      handleCancel(detail.number, detail.id);
                    }}
                  >
                    Annuler
                  </Button>
                </>
              )}
              {detail.status === "pending" && can("purchase_order:confirm") && (
                <>
                  <Button
                    onClick={() => {
                      setDetailId(null);
                      runAction(
                        () => confirmOrder.mutateAsync(detail.id),
                        "Confirmation impossible",
                        setError,
                      );
                    }}
                  >
                    Confirmer
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    onClick={(e) => {
                      e.stopPropagation();
                      handleCancel(detail.number, detail.id);
                    }}
                  >
                    Annuler
                  </Button>
                </>
              )}
              {detail.status === "received" && (
                <span className="text-small text-muted">
                  Aucune opération possible (reçu).
                </span>
              )}
              <Button
                size="sm"
                variant="ghost"
                title="Télécharger le PDF"
                onClick={() => {
                  setDetailId(null);
                  setPdfOrder(detail);
                }}
              >
                <svg
                  className="w-3.5 h-3.5"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth={2}
                  strokeLinecap="round"
                  strokeLinejoin="round"
                >
                  <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
                  <polyline points="7 10 12 15 17 10" />
                  <line x1="12" y1="15" x2="12" y2="3" />
                </svg>
                PDF
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      )}
    </div>
  );
}
// Onglet : Réceptions (BR)
// ---------------------------------------------------------------------------
function ReceptionsTab() {
  // Liste paginée (lot L1) : tri et pagination côté serveur
  const [sort, setSort] = useState<SortState>(NO_SORT);
  const [page, setPage] = useState(1);

  const { data: receptionPage, isLoading: isLoadingReceptions } =
    usePurchaseReceptionsPage({
      page,
      pageSize: PURCHASE_PAGE_SIZE,
      sort: sort.key,
      order: sort.direction,
    });

  useEffect(() => {
    setPage(1);
  }, [sort.key, sort.direction]);

  const receptionRows = receptionPage?.items ?? [];
  const total = receptionPage?.total ?? 0;
  const pageCount = Math.max(1, Math.ceil(total / PURCHASE_PAGE_SIZE));

  const receptionColumns: EntityColumn<PurchaseReception>[] = [
    {
      key: "number",
      header: "N°",
      sortable: true,
      render: (reception) => (
        <span className="font-medium text-ink">{reception.number}</span>
      ),
    },
    {
      key: "order",
      header: "Bon de commande",
      render: (reception) => orderNumber(reception.order_id),
    },
    {
      key: "warehouse",
      header: "Entrepôt",
      render: (reception) => warehouseName(reception.warehouse_id),
    },
    {
      key: "reception_date",
      header: "Date",
      sortable: true,
      render: (reception) => (
        <span className="whitespace-nowrap">{formatDate(reception.reception_date)}</span>
      ),
    },
    {
      key: "lines",
      header: "Lignes",
      align: "right",
      render: (reception) => (
        <span className="tabular-nums">{reception.lines?.length ?? 0}</span>
      ),
    },
    {
      key: "status",
      header: "Statut",
      sortable: true,
      render: (reception) => <StatusBadge status={reception.status} />,
    },
  ];

  const { data: orders = [] } = usePurchaseOrders();
  const { data: warehouses = [] } = useWarehouses();
  const create = useCreatePurchaseReception();
  const validate = useValidatePurchaseReception();
  const can = usePermission();

  const [error, setError] = useState<string | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [orderId, setOrderId] = useState("");
  const [warehouseId, setWarehouseId] = useState("");
  // Quantités saisies par ligne de BC (clé = order_line_id) ; vide = restant.
  const [qtys, setQtys] = useState<Record<number, string>>({});

  // BC ouverts (confirmés, partiellement reçus ou reçus partiellement)
  const openOrders = orders.filter(
    (o) => o.status === "confirmed" || o.status === "partially_received",
  );

  const { data: orderLines = [] } = usePurchaseOrderLines(
    orderId ? Number(orderId) : null,
  );

  const handleCreate = () =>
    runAction(
      async () => {
        if (!orderId) return setError("Choisissez un bon de commande.");
        if (!warehouseId) return setError("Choisissez un entrepôt.");
        const payloadLines = orderLines
          .map((l) => ({
            order_line_id: l.id,
            description: l.description,
            quantity: Number(qtys[l.id] ?? l.quantity_remaining) || 0,
          }))
          .filter((l) => l.quantity > 0);
        if (payloadLines.length === 0) {
          setError("Aucune quantité à recevoir.");
          return;
        }
        await create.mutateAsync({
          order_id: Number(orderId),
          warehouse_id: Number(warehouseId),
          lines: payloadLines,
        });
        setOrderId("");
        setQtys({});
        setShowForm(false);
      },
      "Création de la réception impossible",
      setError,
    );

  const warehouseName = (id: number) =>
    warehouses.find((w) => w.id === id)?.name ?? `#${id}`;

  const orderNumber = (id: number) =>
    orders.find((o) => o.id === id)?.number ?? `#${id}`;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <p className="text-body text-muted">
          {total} réception(s) — validation = mouvement de stock
          entrant
        </p>
        {can("purchase_reception:create") && (
          <Button
            variant="outline"
            onClick={() => {
              setError(null);
              setShowForm(true);
            }}
          >
            + Nouvelle réception
          </Button>
        )}
      </div>

      {error && !showForm && <Notice tone="danger">{error}</Notice>}

      <FormDialog
        open={showForm}
        onOpenChange={setShowForm}
        title="Nouvelle réception (BR)"
        description="Choisissez la commande reçue, puis ajustez les quantités."
        size="lg"
        error={error}
        pending={create.isPending}
        submitLabel="Créer la réception"
        submitOnEnter={false}
        onSubmit={handleCreate}
      >
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field label="Bon de commande" required>
            {({ id }) => (
              <Select
                id={id}
                value={orderId}
                onChange={(e) => {
                  setOrderId(e.target.value);
                  setQtys({});
                }}
              >
                <option value="">— Bon de commande confirmé —</option>
                {openOrders.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.number}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <Field label="Entrepôt" required>
            {({ id }) => (
              <Select
                id={id}
                value={warehouseId}
                onChange={(e) => setWarehouseId(e.target.value)}
              >
                <option value="">— Entrepôt —</option>
                {warehouses.map((w) => (
                  <option key={w.id} value={w.id}>
                    {w.name}
                  </option>
                ))}
              </Select>
            )}
          </Field>
        </div>

        {orderId && orderLines.length > 0 && (
          <div className="space-y-2">
            <p className="text-micro font-semibold uppercase text-muted">
              Quantités reçues (restant par défaut)
            </p>
            {orderLines.map((l) => (
              <div
                key={l.id}
                className="flex flex-wrap items-center gap-2 text-body"
              >
                <span className="min-w-52 flex-1 text-ink">
                  {l.description ?? `Ligne #${l.id}`}
                </span>
                <span className="text-small text-faint">
                  restant : {l.quantity_remaining} {l.unit ?? ""}
                </span>
                <NumberInput aria-label="Quantité"
                  className="w-24 rounded-control border border-line px-2 py-1.5 text-right text-body"
                  min="0"
                  step="any"
                  title="Quantité reçue"
                  value={qtys[l.id] ?? String(l.quantity_remaining)}
                  onChange={(v, raw) => setQtys({ ...qtys, [l.id]: (raw === "" ? "" : String(v)) })}
                />
              </div>
            ))}
          </div>
        )}
      </FormDialog>

      <EntityTable
        columns={receptionColumns}
        rows={receptionRows}
        rowKey={(reception) => reception.id}
        loading={isLoadingReceptions}
        emptyLabel="Aucune réception."
        sort={sort}
        onSortChange={setSort}
        page={page}
        pageCount={pageCount}
        total={total}
        onPageChange={setPage}
        rowActions={(reception) => (
          <RowActions
            actions={[
              {
                key: "validate",
                label: "Valider la réception",
                icon: <CheckCircle2 className="h-4 w-4" />,
                onSelect: () =>
                  runAction(
                    () => validate.mutateAsync(reception.id),
                    "Validation impossible",
                    setError,
                  ),
                hidden:
                  reception.status !== "draft" ||
                  !can("purchase_reception:validate"),
              },
            ]}
          />
        )}
      />
    </div>
  );
}

// ---------------------------------------------------------------------------
// Onglet : Factures fournisseur
// ---------------------------------------------------------------------------
type InvoiceLinePayload = {
  order_line_id?: number;
  description?: string | null;
  quantity: number;
  unit_price: number;
  tax_rate?: number;
};

function InvoicesTab() {
  // Liste paginée (lot L1) : tri et pagination côté serveur
  const [sort, setSort] = useState<SortState>(NO_SORT);
  const [page, setPage] = useState(1);

  const { data: invoicePage, isLoading: isLoadingInvoices } = useSupplierInvoicesPage({
    page,
    pageSize: PURCHASE_PAGE_SIZE,
    sort: sort.key,
    order: sort.direction,
  });

  useEffect(() => {
    setPage(1);
  }, [sort.key, sort.direction]);

  const invoiceRows = invoicePage?.items ?? [];
  const total = invoicePage?.total ?? 0;
  const pageCount = Math.max(1, Math.ceil(total / PURCHASE_PAGE_SIZE));

  const invoiceColumns: EntityColumn<SupplierInvoice>[] = [
    {
      key: "reference",
      header: "Référence",
      sortable: true,
      render: (invoice) => (
        <div className="min-w-0">
          <p className="font-medium text-ink">{invoice.reference}</p>
          {invoice.supplier_invoice_number && (
            <p className="truncate text-tiny text-faint">
              N° fournisseur : {invoice.supplier_invoice_number}
            </p>
          )}
        </div>
      ),
    },
    {
      key: "supplier",
      header: "Fournisseur",
      render: (invoice) => supplierName(invoice.supplier_id),
    },
    {
      key: "invoice_date",
      header: "Date",
      sortable: true,
      render: (invoice) => (
        <div className="whitespace-nowrap">
          <p>{formatDate(invoice.invoice_date)}</p>
          {invoice.due_date && (
            <p className="text-tiny text-faint">
              échéance {formatDate(invoice.due_date)}
            </p>
          )}
        </div>
      ),
    },
    {
      key: "amount_total",
      header: "Total TTC",
      align: "right",
      sortable: true,
      render: (invoice) => (
        <span className="tabular-nums text-ink">{formatCurrency(invoice.amount_total)}</span>
      ),
    },
    {
      key: "amount_due",
      header: "Reste dû",
      align: "right",
      render: (invoice) => (
        <span
          className={`tabular-nums ${
            Number(invoice.amount_due) > 0 ? "font-medium text-danger" : "text-muted"
          }`}
        >
          {formatCurrency(invoice.amount_due)}
        </span>
      ),
    },
    {
      key: "matching",
      header: "Rapprochement",
      render: (invoice) =>
        invoice.matching_status ? (
          <StatusBadge status={invoice.matching_status} />
        ) : (
          <span className="text-tiny text-faint">non rapprochée</span>
        ),
    },
    {
      key: "status",
      header: "Statut",
      sortable: true,
      render: (invoice) => <StatusBadge status={invoice.status} />,
    },
  ];

  const { data: suppliers = [] } = useSuppliers();
  const { data: orders = [] } = usePurchaseOrders();
  const create = useCreateSupplierInvoice();
  const matchInv = useMatchSupplierInvoice();
  const postInv = usePostSupplierInvoice();
  const payInv = usePaySupplierInvoice();
  const can = usePermission();

  const [error, setError] = useState<string | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [supplierId, setSupplierId] = useState("");
  const [orderId, setOrderId] = useState("");
  const [supplierRef, setSupplierRef] = useState("");
  const [invoiceDate, setInvoiceDate] = useState("");
  const [dueDate, setDueDate] = useState("");
  const [freeLines, setFreeLines] = useState<LineDraft[]>([{ ...EMPTY_LINE }]);
  const [qtys, setQtys] = useState<Record<number, string>>({});
  const [prices, setPrices] = useState<Record<number, string>>({});
  const [matchView, setMatchView] = useState<{
    invoiceId: number;
    result: MatchingResult;
  } | null>(null);
  const [payId, setPayId] = useState<number | null>(null);
  const [payAmount, setPayAmount] = useState("");
  const [historyInvoice, setHistoryInvoice] = useState<SupplierInvoice | null>(null);

  const { data: orderLines = [] } = usePurchaseOrderLines(
    orderId ? Number(orderId) : null,
  );

  const supplierName = (id: number) =>
    findSocleRow(suppliers, id)?.name ?? `#${id}`;

  // BC du fournisseur sélectionné (hors brouillon / annulés)
  const supplierOrders = orders.filter(
    (o) =>
      Number(supplierId) > 0 &&
      // Un bon « à répartir » se facture auprès de chacun de ses fournisseurs.
      (o.supplier_id === null || o.supplier_id === Number(supplierId)) &&
      !["draft", "pending", "cancelled"].includes(o.status),
  );

  const handleCreate = () =>
    runAction(
      async () => {
        if (!supplierId) {
          setError("Choisissez un fournisseur.");
          return;
        }
        let payloadLines: InvoiceLinePayload[];
        if (orderId) {
          payloadLines = orderLines.map((l) => ({
            order_line_id: l.id,
            description: l.description,
            quantity: Number(qtys[l.id] ?? l.quantity) || 0,
            unit_price: Number(prices[l.id] ?? l.unit_price) || 0,
            tax_rate: l.tax_rate,
          }));
        } else {
          payloadLines = freeLines
            .map((l) => ({
              description: l.description.trim(),
              quantity: Number(l.quantity) || 0,
              unit_price: Number(l.price) || 0,
              tax_rate: 0,
            }))
            .filter((l) => (l.description ?? "").length > 0);
        }
        if (payloadLines.length === 0) {
          setError("Ajoutez au moins une ligne avec une désignation.");
          return;
        }
        await create.mutateAsync({
          supplier_id: Number(supplierId),
          order_id: orderId ? Number(orderId) : null,
          supplier_invoice_number: supplierRef || null,
          invoice_date: invoiceDate || null,
          due_date: dueDate || null,
          lines: payloadLines,
        });
        setSupplierId("");
        setOrderId("");
        setSupplierRef("");
        setInvoiceDate("");
        setDueDate("");
        setQtys({});
        setPrices({});
        setFreeLines([{ ...EMPTY_LINE }]);
        setShowForm(false);
      },
      "Création de la facture impossible",
      setError,
    );

  const handleMatch = (invoiceId: number) =>
    runAction(
      async () => {
        const result = await matchInv.mutateAsync(invoiceId);
        setMatchView({ invoiceId, result });
      },
      "Rapprochement impossible",
      setError,
    );

  const handlePay = (invoiceId: number) =>
    runAction(
      async () => {
        const amount = Number(payAmount);
        if (!amount || amount <= 0) {
          setError("Indiquez le montant réglé.");
          return;
        }
        await payInv.mutateAsync({ id: invoiceId, data: { amount } });
        setPayId(null);
        setPayAmount("");
      },
      "Règlement impossible",
      setError,
    );

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <p className="text-body text-muted">
          {total} facture(s) — rapprochement 3 voies, comptabilisation
          et règlements
        </p>
        {can("purchase_invoice:edit") && (
          <Button
            variant="outline"
            onClick={() => {
              setError(null);
              setShowForm(true);
            }}
          >
            + Nouvelle facture
          </Button>
        )}
      </div>

      {error && !showForm && <Notice tone="danger">{error}</Notice>}

      <FormDialog
        open={showForm}
        onOpenChange={setShowForm}
        title="Nouvelle facture fournisseur"
        description="À partir d'un bon de commande, ou libre."
        size="lg"
        error={error}
        pending={create.isPending}
        submitLabel="Créer la facture"
        submitOnEnter={false}
        onSubmit={handleCreate}
      >
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <Field label="Fournisseur" required>
            {({ id }) => (
              <Select
                id={id}
                value={supplierId}
                onChange={(e) => {
                  setSupplierId(e.target.value);
                  setOrderId("");
                  setQtys({});
                  setPrices({});
                }}
              >
                <option value="">— Fournisseur —</option>
                {suppliers
                  .filter((s) => s.is_active)
                  .map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
              </Select>
            )}
          </Field>
          <Field label="Bon de commande">
            {({ id }) => (
              <Select
                id={id}
                value={orderId}
                onChange={(e) => {
                  setOrderId(e.target.value);
                  setQtys({});
                  setPrices({});
                }}
              >
                <option value="">— Facture libre (sans BC) —</option>
                {supplierOrders.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.number}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <Field label="N° facture fournisseur">
            {({ id }) => (
              <Input
                id={id}
                placeholder="N° facture fournisseur"
                value={supplierRef}
                onChange={(e) => setSupplierRef(e.target.value)}
              />
            )}
          </Field>
          <Field label="Date de facture">
            {({ id }) => (
              <Input
                id={id}
                type="date"
                value={invoiceDate}
                onChange={(e) => setInvoiceDate(e.target.value)}
              />
            )}
          </Field>
          <Field label="Échéance">
            {({ id }) => (
              <Input
                id={id}
                type="date"
                value={dueDate}
                onChange={(e) => setDueDate(e.target.value)}
              />
            )}
          </Field>
        </div>

        {orderId ? (
          <div className="space-y-2">
            <p className="text-micro font-semibold uppercase text-muted">
              Lignes du bon de commande (quantités et prix modifiables)
            </p>
            {orderLines.map((l) => (
              <div
                key={l.id}
                className="flex flex-wrap items-center gap-2 text-body"
              >
                <span className="min-w-52 flex-1 text-ink">
                  {l.description ?? `Ligne #${l.id}`}
                </span>
                <NumberInput aria-label="Quantité"
                  className="w-24 rounded-control border border-line px-2 py-1.5 text-right text-body"
                  min="0"
                  step="any"
                  title="Quantité facturée"
                  value={qtys[l.id] ?? String(l.quantity)}
                  onChange={(v, raw) => setQtys({ ...qtys, [l.id]: (raw === "" ? "" : String(v)) })}
                />
                <NumberInput aria-label="Prix unitaire"
                  className="w-32 rounded-control border border-line px-2 py-1.5 text-right text-body"
                  min="0"
                  step="any"
                  title="Prix unitaire facturé"
                  value={prices[l.id] ?? String(l.unit_price)}
                  onChange={(v, raw) => setPrices({ ...prices, [l.id]: (raw === "" ? "" : String(v)) })}
                />
              </div>
            ))}
          </div>
        ) : (
          <LineEditor lines={freeLines} setLines={setFreeLines} priceLabel="Prix HT" />
        )}
      </FormDialog>

      {matchView && (
        <Card className="space-y-2 p-4">
          <div className="flex items-center justify-between">
            <h3 className="font-semibold text-ink">
              Rapprochement —{" "}
              {invoiceRows.find((i) => i.id === matchView.invoiceId)?.reference ??
                `#${matchView.invoiceId}`}
            </h3>
            <Button size="sm" variant="outline" onClick={() => setMatchView(null)}>
              Fermer
            </Button>
          </div>
          <p className="flex items-center gap-2 text-body text-muted">
            Statut : <StatusBadge status={matchView.result.status} />
          </p>
          <p className="text-body text-muted">
            Commandé : {formatCurrency(matchView.result.ordered_total ?? null)} —
            Facturé : {formatCurrency(matchView.result.invoiced_total ?? null)}
          </p>
          {(matchView.result.lines ?? []).some(
            (l) => (l.issues ?? []).length > 0,
          ) && (
            <ul className="list-inside list-disc text-body">
              {(matchView.result.lines ?? [])
                .filter((l) => (l.issues ?? []).length > 0)
                .map((l, i) => (
                  <li key={i} className="text-warning">
                    {l.description ?? `Ligne ${i + 1}`} :{" "}
                    {(l.issues ?? []).join(", ")}
                  </li>
                ))}
            </ul>
          )}
        </Card>
      )}

      <EntityTable
        columns={invoiceColumns}
        rows={invoiceRows}
        rowKey={(invoice) => invoice.id}
        loading={isLoadingInvoices}
        emptyLabel="Aucune facture fournisseur."
        sort={sort}
        onSortChange={setSort}
        page={page}
        pageCount={pageCount}
        total={total}
        onPageChange={setPage}
        rowActions={(invoice) => (
          <RowActions
            actions={[
              {
                key: "match",
                label: "Rapprocher (3 voies)",
                icon: <CheckCircle2 className="h-4 w-4" />,
                onSelect: () => handleMatch(invoice.id),
                hidden: invoice.status !== "draft" || !can("purchase_invoice:edit"),
              },
              {
                key: "post",
                label: "Comptabiliser",
                icon: <CheckCircle2 className="h-4 w-4" />,
                onSelect: () =>
                  runAction(
                    () => postInv.mutateAsync(invoice.id),
                    "Comptabilisation impossible",
                    setError,
                  ),
                hidden: invoice.status !== "draft" || !can("purchase_invoice:post"),
              },
              {
                key: "payments",
                label: "Historique des règlements",
                icon: <History className="h-4 w-4" />,
                onSelect: () => setHistoryInvoice(invoice),
                hidden: (invoice.payments ?? []).length === 0,
              },
              {
                key: "pay",
                label: "Régler",
                icon: <ChevronRight className="h-4 w-4" />,
                onSelect: () => {
                  setPayAmount(String(invoice.amount_due));
                  setPayId(invoice.id);
                },
                hidden:
                  !["posted", "partially_paid"].includes(invoice.status) ||
                  !can("purchase_invoice:pay"),
                separatorBefore: true,
              },
            ]}
          />
        )}
      />

      {/* Règlement : montant saisi dans une boîte de dialogue dédiée plutôt
          qu'en ligne, où il écrasait la colonne d'actions. */}
      <Dialog open={payId !== null} onOpenChange={(open) => !open && setPayId(null)}>
        <DialogContent className="sm:max-w-[380px]">
          <DialogHeader>
            <DialogTitle>Régler la facture fournisseur</DialogTitle>
            <DialogDescription>
              Le montant est imputé au reste dû et enregistré en trésorerie.
            </DialogDescription>
          </DialogHeader>
          <NumberInput aria-label="Montant à payer"
            className="w-full rounded-control border border-line px-3 py-2 text-right text-body"
            min="0"
            step="any"
            title="Montant réglé"
            value={payAmount}
            onChange={(v, raw) => setPayAmount(raw === "" ? "" : String(v))}
          />
          <div className="flex justify-end gap-2">
            <Button
              onClick={() => payId !== null && handlePay(payId)}
              disabled={payInv.isPending}
            >
              {payInv.isPending ? "Enregistrement…" : "Enregistrer le règlement"}
            </Button>
          </div>
        </DialogContent>
      </Dialog>

      <Dialog
        open={historyInvoice !== null}
        onOpenChange={(open) => !open && setHistoryInvoice(null)}
      >
        <DialogContent className="sm:max-w-[640px]">
          <DialogHeader>
            <DialogTitle>
              Règlements — {historyInvoice?.reference ?? ""}
            </DialogTitle>
            <DialogDescription>
              Chaque règlement est comptabilisé séparément (D 401 / C trésorerie).
            </DialogDescription>
          </DialogHeader>
          <div className="max-h-80 overflow-auto rounded-control border border-line">
            <table className="w-full text-body">
              <thead>
                <tr className="border-b border-line text-left text-micro uppercase tracking-[0.06em] text-muted">
                  <th className="px-3 py-2">Référence</th>
                  <th className="px-3 py-2">Date</th>
                  <th className="px-3 py-2">Trésorerie</th>
                  <th className="px-3 py-2 text-right">Montant</th>
                </tr>
              </thead>
              <tbody>
                {(historyInvoice?.payments ?? []).map((payment) => (
                  <tr key={payment.id} className="border-b border-line last:border-0">
                    <td className="px-3 py-2 font-medium text-ink">
                      {payment.reference}
                    </td>
                    <td className="px-3 py-2 text-muted">
                      {payment.payment_date ? formatDate(payment.payment_date) : "—"}
                    </td>
                    <td className="px-3 py-2 text-muted">
                      {payment.treasury === "cash"
                        ? "Caisse"
                        : payment.treasury === "mobile_money"
                          ? "Mobile Money"
                          : "Banque"}
                      {payment.journal_code ? ` · ${payment.journal_code}` : ""}
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums text-ink">
                      {formatCurrency(payment.amount)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <DialogFooter>
            <p className="mr-auto text-small text-muted">
              Total réglé :{" "}
              <span className="font-medium text-ink">
                {formatCurrency(
                  (historyInvoice?.payments ?? []).reduce(
                    (sum, payment) => sum + Number(payment.amount || 0),
                    0,
                  ),
                )}
              </span>
            </p>
            <Button variant="outline" onClick={() => setHistoryInvoice(null)}>
              Fermer
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Onglet : Fournisseurs
// ---------------------------------------------------------------------------
function SuppliersTab() {
  // Liste paginée (lot L1) : recherche et tri côté serveur
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [sort, setSort] = useState<SortState>(NO_SORT);
  const [page, setPage] = useState(1);

  const { data: supplierPage, isLoading: isLoadingSuppliers } = useSuppliersPage({
    page,
    pageSize: PURCHASE_PAGE_SIZE,
    search: debouncedSearch,
    sort: sort.key,
    order: sort.direction,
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
  }, [sort.key, sort.direction]);

  const supplierRows = supplierPage?.items ?? [];
  const total = supplierPage?.total ?? 0;
  const pageCount = Math.max(1, Math.ceil(total / PURCHASE_PAGE_SIZE));

  const supplierColumns: EntityColumn<Supplier>[] = [
    {
      key: "name",
      header: "Nom",
      sortable: true,
      render: (supplier) => (
        <span className="text-body font-medium text-ink">{supplier.name}</span>
      ),
    },
    {
      key: "code",
      header: "Code",
      sortable: true,
      render: (supplier) => (
        <span className="tabular-nums text-small text-muted">{supplier.code ?? "—"}</span>
      ),
    },
    {
      key: "supplier_account",
      header: "Compte auxiliaire",
      render: (supplier) => (
        <span className="tabular-nums">{supplier.supplier_account ?? "—"}</span>
      ),
    },
    {
      key: "contact",
      header: "Contact",
      render: (supplier) => (
        <div className="min-w-0">
          <p className="truncate text-small text-ink">{supplier.phone ?? "—"}</p>
          {supplier.email && (
            <p className="truncate text-tiny text-faint">{supplier.email}</p>
          )}
        </div>
      ),
    },
    {
      key: "delivery_days",
      header: "Délai livr.",
      align: "right",
      render: (supplier) =>
        supplier.delivery_days != null ? `${supplier.delivery_days} j` : "—",
    },
    {
      key: "rating",
      header: "Note",
      render: (supplier) =>
        supplier.rating != null ? (
          <span className="whitespace-nowrap text-warning">
            {"★".repeat(Math.round(supplier.rating))}
            {"☆".repeat(5 - Math.round(supplier.rating))}
            <span className="ml-1 text-tiny text-muted">
              ({Number(supplier.rating).toFixed(1)})
            </span>
          </span>
        ) : (
          <span className="text-tiny text-faint">non noté</span>
        ),
    },
    {
      key: "is_active",
      header: "Actif",
      render: (supplier) =>
        supplier.is_active ? (
          <span className="inline-flex rounded-chip bg-success-soft px-2 py-0.5 text-micro font-medium text-success">
            Oui
          </span>
        ) : (
          <span className="inline-flex rounded-chip bg-subtle px-2 py-0.5 text-micro font-medium text-muted">
            Non
          </span>
        ),
    },
  ];

  const remove = useDeleteSupplier();
  const rate = useRateSupplier();
  const can = usePermission();
  const confirm = useConfirm();

  const [error, setError] = useState<string | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [edited, setEdited] = useState<Supplier | null>(null);
  const [rateId, setRateId] = useState<number | null>(null);
  const [rateValue, setRateValue] = useState("3");

  const openForm = (supplier: Supplier | null) => {
    setEdited(supplier);
    setFormOpen(true);
  };

  const handleRate = (supplierId: number) =>
    runAction(
      async () => {
        const value = Number(rateValue);
        if (!value || value < 1 || value > 5) {
          setError("La note doit être comprise entre 1 et 5.");
          return;
        }
        await rate.mutateAsync({ id: supplierId, rating: value });
        setRateId(null);
      },
      "Notation impossible",
      setError,
    );

  const handleDelete = async (supplierName: string, supplierId: number) => {
    const { confirmed } = await confirm(
      confirmDeleteOptions(`${supplierName} — Supprimer ce fournisseur ?`),
    );
    if (!confirmed) return;
    await runAction(
      () => remove.mutateAsync(supplierId),
      "Suppression impossible",
      setError,
    );
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <p className="text-body text-muted">{total} fournisseur(s)</p>
        {can("purchase:create") && (
          <Button onClick={() => openForm(null)}>
            <Plus className="h-4 w-4" />
            Ajouter un fournisseur
          </Button>
        )}
      </div>

      {error && <Notice tone="danger">{error}</Notice>}

      <PartnerFormScreen
        open={formOpen}
        onOpenChange={setFormOpen}
        partner={edited}
        defaultKind="supplier"
        fromPurchases
      />

      <EntityTable
        columns={supplierColumns}
        rows={supplierRows}
        rowKey={(supplier) => supplier.id}
        loading={isLoadingSuppliers}
        emptyLabel="Aucun fournisseur."
        sort={sort}
        onSortChange={setSort}
        search={search}
        onSearchChange={setSearch}
        searchPlaceholder="Rechercher un nom ou un code…"
        page={page}
        pageCount={pageCount}
        total={total}
        onPageChange={setPage}
        rowActions={(supplier) => (
          <RowActions
            actions={[
              {
                key: "edit",
                label: "Modifier",
                icon: <Edit className="h-4 w-4" />,
                onSelect: () => openForm(supplier),
                hidden: !can("purchase:edit"),
              },
              {
                key: "rate",
                label: "Noter",
                icon: <CheckCircle2 className="h-4 w-4" />,
                onSelect: () => {
                  setRateValue(supplier.rating != null ? String(supplier.rating) : "3");
                  setRateId(supplier.id);
                },
                hidden: !can("purchase:edit"),
              },
              {
                key: "delete",
                label: "Supprimer",
                icon: <Trash2 className="h-4 w-4" />,
                onSelect: () => handleDelete(supplier.name, supplier.id),
                hidden: !can("purchase:delete"),
                danger: true,
                separatorBefore: true,
              },
            ]}
          />
        )}
      />

      {/* Notation : petite boîte de dialogue, plutôt qu'un sélecteur en ligne
          qui écrasait la colonne d'actions. */}
      <Dialog open={rateId !== null} onOpenChange={(open) => !open && setRateId(null)}>
        <DialogContent className="sm:max-w-[380px]">
          <DialogHeader>
            <DialogTitle>Noter le fournisseur</DialogTitle>
            <DialogDescription>
              La note pondère le classement des suggestions d&apos;achat.
            </DialogDescription>
          </DialogHeader>
          <div className="flex items-center gap-2">
            <select aria-label="Note du fournisseur"
              className="rounded-control border border-line px-3 py-2 text-body"
              value={rateValue}
              onChange={(e) => setRateValue(e.target.value)}
            >
              {[1, 2, 3, 4, 5].map((value) => (
                <option key={value} value={value}>
                  {value} / 5
                </option>
              ))}
            </select>
            <Button
              onClick={() => rateId !== null && handleRate(rateId)}
              disabled={rate.isPending}
            >
              {rate.isPending ? "Enregistrement…" : "Enregistrer"}
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Onglet : Suggestions (note, délai, dernier prix)
// ---------------------------------------------------------------------------
function SuggestTable({
  items,
  loading,
}: {
  items: {
    id: number;
    name: string;
    rating: number | null;
    delivery_days: number | null;
    last_price: number | null;
  }[];
  loading: boolean;
}) {
  if (loading) {
    return <RowsSkeleton />;
  }
  if (items.length === 0) {
    return (
      <p className="p-8 text-center text-body text-muted">
        Aucune suggestion — l&apos;historique se remplit avec vos achats.
      </p>
    );
  }
  return (
    <table className="w-full text-body">
      <thead className="border-b border-line bg-subtle">
        <tr>
          <th className="px-4 py-3 text-left text-micro font-semibold uppercase text-muted">Nom</th>
          <th className="px-4 py-3 text-left text-micro font-semibold uppercase text-muted">Note</th>
          <th className="px-4 py-3 text-right text-micro font-semibold uppercase text-muted">Délai</th>
          <th className="px-4 py-3 text-right text-micro font-semibold uppercase text-muted">Dernier prix</th>
        </tr>
      </thead>
      <tbody className="divide-y divide-line">
        {items.map((s) => (
          <tr key={s.id} className="hover:bg-subtle">
            <td className="px-4 py-2.5 font-medium text-ink">{s.name}</td>
            <td className="px-4 py-2.5">
              {s.rating != null ? `${Number(s.rating).toFixed(1)} / 5` : "—"}
            </td>
            <td className="px-4 py-2.5 text-right">
              {s.delivery_days != null ? `${s.delivery_days} j` : "—"}
            </td>
            <td className="px-4 py-2.5 text-right tabular-nums">
              {s.last_price != null ? formatCurrency(s.last_price) : "—"}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function SuggestionsTab() {
  const { data: supSuggestions = [], isLoading: loadingSup } =
    useSupplierSuggestions();
  const { data: prodSuggestions = [], isLoading: loadingProd } =
    usePriceSuggestions();

  return (
    <div className="space-y-4">
      <Card className="overflow-x-auto p-0">
        <h2 className="px-4 pt-4 font-semibold text-ink">
          Fournisseurs suggérés
        </h2>
        <p className="px-4 pb-2 text-body text-muted">
          Classement selon la note, le délai de livraison et le dernier prix
          constaté.
        </p>
        <SuggestTable items={supSuggestions} loading={loadingSup} />
      </Card>
      <Card className="overflow-x-auto p-0">
        <h2 className="px-4 pt-4 font-semibold text-ink">
          Historique de prix par produit
        </h2>
        <p className="px-4 pb-2 text-body text-muted">
          Derniers prix d&apos;achat observés pour préparer vos négociations.
        </p>
        <SuggestTable items={prodSuggestions} loading={loadingProd} />
      </Card>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Onglet : Besoins issus des ventes (commandes confirmées)
// ---------------------------------------------------------------------------
function NeedsTab() {
  const { data: orders = [], isLoading } = useConfirmedOrders();
  const { data: products = [] } = useProducts();

  // Agrège les besoins d'achat de toutes les commandes confirmées
  const byProduct = new Map<
    number,
    { name: string; quantity: number; sellByLength: boolean }
  >();
  for (const o of orders) {
    if (o.status !== "confirmed") continue;
    for (const l of o.lines ?? []) {
      const toBuy = Number(l.quantity_to_purchase ?? 0);
      if (toBuy <= 0 || !l.product_id) continue;
      const existing = byProduct.get(l.product_id);
      const name =
        l.description ??
        products.find((p) => p.id === l.product_id)?.name ??
        `#${l.product_id}`;
      if (existing) {
        existing.quantity += toBuy;
      } else {
        byProduct.set(l.product_id, {
          name,
          quantity: toBuy,
          sellByLength: l.sell_by_length,
        });
      }
    }
  }
  const needs = [...byProduct.entries()].map(([productId, info]) => ({
    productId,
    ...info,
  }));

  return (
    <div className="space-y-4">
      <p className="text-body text-muted">
        Besoins d&apos;achat issus des commandes confirmées (à acheter auprès
        des fournisseurs).
      </p>
      <Card className="overflow-hidden p-0">
        {isLoading ? (
          <RowsSkeleton />
        ) : needs.length === 0 ? (
          <p className="p-10 text-center text-body text-muted">
            Aucun besoin d&apos;achat en cours.
          </p>
        ) : (
          <table className="w-full text-body">
            <thead>
              <tr className="border-b border-line text-left text-micro uppercase tracking-[0.06em] text-muted">
                <th className="px-4 py-3">Produit</th>
                <th className="px-4 py-3 text-right">Quantité à acheter</th>
              </tr>
            </thead>
            <tbody>
              {needs.map((n) => (
                <tr
                  key={n.productId}
                  className="border-b border-line hover:bg-subtle"
                >
                  <td className="px-4 py-3 font-medium text-ink">
                    {n.name}
                    {n.sellByLength && (
                      <span className="ml-2 rounded-full bg-info-soft px-2 py-0.5 text-small text-info">
                        au m
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-3 text-right font-semibold text-warning">
                    {n.quantity}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </div>
  );
}











