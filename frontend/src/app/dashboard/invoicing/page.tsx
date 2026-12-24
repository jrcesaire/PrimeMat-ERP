/**
 * Page Facturation — factures, facturation depuis commande, impression.
 */
"use client";

import { useEffect, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { CheckCircle2, Eye, Printer, Trash2, Wallet } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { EntityTable, type EntityColumn } from "@/components/ui/entity-table";
import { RowActions } from "@/components/shared/row-actions";
import { ExportButton } from "@/components/shared/export-button";
import { ViewSwitcher } from "@/components/shared/view-switcher";
import {
  useInvoicesPage,
  useInvoiceSummary,
  useBillableOrders,
  useCreateInvoiceFromOrder,
  usePostInvoice,
  useDeleteInvoice,
  type Invoice,
} from "@/hooks/useOperations";
import { usePermission } from "@/hooks/useAuth";
import { useConfirm } from "@/components/ui/confirm";
import {
  confirmDeleteOptions,
  confirmPostOptions,
} from "@/components/ui/confirm";
import { printInvoice } from "@/lib/api/pdf";
import { paymentLinkForInvoice } from "@/lib/payment-prefill";
import { NO_SORT, pageCountOf, type SortState } from "@/lib/table";
import { cn, formatCurrency, formatDate, lastRouteSegment, STATUS_LABELS, StatusBadge } from "@/lib/utils";

/** Vue du module Facturation (sous-routes « Créer » / « Liste »). */
export type InvoicingView = "new" | "list";

/** Sous-route → vue : /dashboard/invoicing/new ouvre la création. */
function viewFromPath(pathname: string | null): InvoicingView {
  return lastRouteSegment(pathname) === "new" ? "new" : "list";
}

export default function InvoicingPage() {
  const router = useRouter();
  const pathname = usePathname();
  const [page, setPage] = useState(1);
  const pageSize = 20;
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [sort, setSort] = useState<SortState>(NO_SORT);

  // Recherche différée (300 ms) + retour à la première page (lot L7)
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

  const { data: invoicesPage, isLoading: isLoadingPage } = useInvoicesPage({
    page,
    pageSize,
    q: debouncedSearch,
    sort: sort.key,
    order: sort.direction,
  });
  const invoices = invoicesPage?.items ?? [];
  const total = invoicesPage?.total ?? 0;
  const { data: summary } = useInvoiceSummary();
  const {
    data: billable = [],
    isLoading: loadingBillable,
    isError: billableError,
  } = useBillableOrders();
  const createInvoice = useCreateInvoiceFromOrder();
  const postInvoice = usePostInvoice();
  const deleteInvoice = useDeleteInvoice();
  const can = usePermission();
  const canPostInvoice = can("invoice:edit");
  const canDeleteInvoice = can("invoice:delete");
  const canCollectPayment = can("payment:create");
  const confirm = useConfirm();

  const [orderId, setOrderId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<InvoicingView>(viewFromPath(pathname));

  const handleDeleteInvoice = async (reference: string, invoiceId: number) => {
    const { confirmed } = await confirm(
      confirmDeleteOptions(
        `la facture ${reference} — Seules les factures en brouillon et sans paiement peuvent être supprimées.`,
      ),
    );
    if (!confirmed) {
      return;
    }
    try {
      await deleteInvoice.mutateAsync(invoiceId);
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })
        ?.response?.data?.detail;
      alert(typeof detail === "string" ? detail : "Erreur lors de la suppression");
    }
  };

  const handlePostInvoice = async (reference: string, invoiceId: number) => {
    const { confirmed } = await confirm(
      confirmPostOptions(
        `la facture ${reference} — Elle sera comptabilisée et ne pourra plus être modifiée.`,
      ),
    );
    if (!confirmed) {
      return;
    }
    try {
      await postInvoice.mutateAsync(invoiceId);
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })
        ?.response?.data?.detail;
      alert(typeof detail === "string" ? detail : "Erreur lors de la confirmation");
    }
  };

  const handleCreate = async () => {
    setError(null);
    if (!orderId) return setError("Choisissez une commande.");
    try {
      const invoice = await createInvoice.mutateAsync({ orderId });
      setOrderId(null);
      router.push(`/dashboard/invoicing/${invoice.id}`);
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setError(typeof detail === "string" ? detail : "Erreur lors de la facturation");
    }
  };

  /**
   * Colonnes de la liste (lot L1) : déclaratives. Le composant `EntityTable`
   * gère le rendu du tableau, la pagination et le menu d'actions.
   */
  const invoiceColumns: EntityColumn<Invoice>[] = [
    {
      key: "reference",
      header: "Référence",
      sortable: true,
      render: (inv) => <span className="font-medium text-ink">{inv.reference}</span>,
    },
    {
      key: "invoice_date",
      header: "Date",
      sortable: true,
      render: (inv) => <span className="text-muted">{formatDate(inv.invoice_date)}</span>,
    },
    {
      key: "status",
      header: "Statut",
      sortable: true,
      render: (inv) => <StatusBadge status={inv.status} />,
    },
    {
      key: "amount_total",
      header: "Total",
      sortable: true,
      align: "right",
      render: (inv) => <span className="font-semibold">{formatCurrency(inv.amount_total)}</span>,
    },
    {
      key: "paid_amount",
      header: "Payé",
      align: "right",
      render: (inv) => <span className="text-muted">{formatCurrency(inv.paid_amount)}</span>,
    },
    {
      key: "due",
      header: "Reste",
      align: "right",
      render: (inv) => {
        // Rouge réservé à ce qui est réellement dû : ni un brouillon, ni une
        // facture annulée, ni un solde nul.
        const due = Math.max(inv.amount_total - inv.paid_amount, 0);
        const owed = due > 0 && ["posted", "partially_paid"].includes(inv.status);
        return (
          <span className={owed ? "font-semibold text-danger" : "text-muted"}>
            {formatCurrency(inv.status === "cancelled" ? 0 : due)}
          </span>
        );
      },
    },
  ];

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-page font-semibold leading-tight text-ink">Facturation</h1>
          <p className="text-body text-muted">Factures clients</p>
        </div>
        <ExportButton
          endpoint="/invoicing/invoices/export"
          fallbackName="factures"
        />
      </div>

      <ViewSwitcher
        value={view}
        onChange={setView}
        options={[
          { key: "new", label: "Créer une facture" },
          { key: "list", label: "Liste des factures" },
        ]}
      />

      {/* Facturer une commande */}
      <Card className={cn("space-y-3 p-4", view !== "new" && "hidden")}>
        <div>
          <h2 className="font-semibold text-ink">Facturer une commande</h2>
          <p className="text-small text-muted">
            Commandes restant à facturer — le statut est rappelé quand la commande
            n&apos;est pas encore confirmée.
          </p>
        </div>
        {error && <div className="rounded-control bg-danger-soft p-3 text-body text-danger">{error}</div>}
        <div className="flex flex-wrap items-center gap-2">
          <select aria-label="Commande à facturer"
            className="min-w-64 rounded-control border border-line px-3 py-2 text-body"
            value={orderId ?? ""}
            disabled={loadingBillable}
            onChange={(e) => setOrderId(e.target.value ? Number(e.target.value) : null)}
          >
            <option value="">
              {loadingBillable ? "Chargement des commandes…" : "— Commande —"}
            </option>
            {billable.map((o) => (
              <option key={o.id} value={o.id}>
                {o.reference} — {formatCurrency(o.remaining_amount)} à facturer
                {o.status === "confirmed"
                  ? ""
                  : ` (${(STATUS_LABELS[o.status]?.label ?? o.status).toLowerCase()})`}
              </option>
            ))}
          </select>
          <Button
            onClick={handleCreate}
            disabled={!orderId || createInvoice.isPending || loadingBillable}
          >
            {createInvoice.isPending ? "Création…" : "Créer la facture"}
          </Button>
          {billableError && (
            <p className="text-small text-danger">
              Impossible de charger les commandes facturables.
            </p>
          )}
          {!loadingBillable && !billableError && billable.length === 0 && (
            <p className="text-small text-faint">
              Aucune commande en attente de facturation : elles sont déjà
              facturées, annulées, ou issues d&apos;une vente comptoir.
            </p>
          )}
        </div>
      </Card>

      {/* Liste des factures — tableau unifié (lot L1) */}
      <Card className={cn("overflow-hidden p-0", view !== "list" && "hidden")}>
        <div className="p-4">
          <EntityTable<Invoice>
            columns={invoiceColumns}
            rows={invoices}
            rowKey={(inv) => inv.id}
            loading={isLoadingPage}
            emptyLabel="Aucune facture."
            onRowClick={(inv) => router.push(`/dashboard/invoicing/${inv.id}`)}
            search={search}
            onSearchChange={setSearch}
            searchPlaceholder="Rechercher une référence…"
            sort={sort}
            onSortChange={setSort}
            page={page}
            pageCount={pageCountOf(total, pageSize)}
            total={total}
            onPageChange={setPage}
            toolbar={
              <div className="flex items-center gap-3">
                <span className="text-small text-faint">
                  {total} facture{total > 1 ? "s" : ""}
                </span>
                {summary && summary.overdue_count > 0 && (
                  <span
                    className="rounded-chip bg-danger-soft px-2 py-0.5 text-tiny font-medium text-danger"
                    title={`${summary.overdue_count} facture(s) échue(s)`}
                  >
                    {summary.overdue_count} échue{summary.overdue_count > 1 ? "s" : ""} ·{" "}
                    {formatCurrency(summary.overdue_amount)}
                  </span>
                )}
              </div>
            }
            rowActions={(inv) => {
              const due = Math.max(inv.amount_total - inv.paid_amount, 0);
              return (
                <RowActions
                  label={`Actions pour la facture ${inv.reference}`}
                  actions={[
                    {
                      key: "open",
                      label: "Voir la facture",
                      icon: <Eye className="h-4 w-4" />,
                      onSelect: () => router.push(`/dashboard/invoicing/${inv.id}`),
                    },
                    {
                      key: "post",
                      label: "Confirmer",
                      icon: <CheckCircle2 className="h-4 w-4" />,
                      hidden: !(inv.status === "draft" && canPostInvoice),
                      onSelect: () => handlePostInvoice(inv.reference, inv.id),
                    },
                    {
                      key: "collect",
                      label: "Encaisser",
                      icon: <Wallet className="h-4 w-4" />,
                      hidden: !(inv.status === "posted" && canCollectPayment && due > 0),
                      onSelect: () => router.push(paymentLinkForInvoice(inv.id)),
                    },
                    {
                      key: "print",
                      label: "Imprimer / PDF",
                      icon: <Printer className="h-4 w-4" />,
                      onSelect: () =>
                        printInvoice(inv.id).catch(() =>
                          alert("Impossible de générer le PDF."),
                        ),
                    },
                    {
                      key: "delete",
                      label: "Supprimer",
                      icon: <Trash2 className="h-4 w-4" />,
                      danger: true,
                      separatorBefore: true,
                      hidden: !(inv.status === "draft" && canDeleteInvoice),
                      onSelect: () => handleDeleteInvoice(inv.reference, inv.id),
                    },
                  ]}
                />
              );
            }}
          />
        </div>
      </Card>
    </div>
  );
}
