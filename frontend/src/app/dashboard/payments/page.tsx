/**
 * Page Paiements — encaissements, reçus imprimables.
 */
"use client";
import { NumberInput } from "@/components/ui/number-input";
import { RowsSkeleton } from "@/components/ui/skeleton";

import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { CheckCircle2, Printer, Receipt, RotateCcw, Trash2 } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { EntityTable, type EntityColumn } from "@/components/ui/entity-table";
import { RowActions } from "@/components/shared/row-actions";
import { buildPaymentDefaults } from "@/lib/payment-prefill";
import {
  usePaymentsPage,
  useCreatePayment,
  useBackToDraftPayment,
  useConfirmPayment,
  useDeletePayment,
  useInvoice,
  useUnpaidInvoices,
  type Payment,
} from "@/hooks/useOperations";
import { useClients } from "@/hooks/useCRM";
import { usePermission } from "@/hooks/useAuth";
import {
  useConfirm,
  confirmBackToDraftOptions,
  confirmDeleteOptions,
} from "@/components/ui/confirm";
import { printReceipt } from "@/lib/api/pdf";
import { ViewSwitcher } from "@/components/shared/view-switcher";
import { pageCountOf, NO_SORT, type SortState } from "@/lib/table";
import { cn, formatCurrency, formatDate, lastRouteSegment, StatusBadge } from "@/lib/utils";

function apiDetail(err: unknown, fallback: string): string {
  const detail = (err as { response?: { data?: { detail?: string } } })
    ?.response?.data?.detail;
  return typeof detail === "string" ? detail : fallback;
}

const METHOD_LABELS: Record<string, string> = {
  cash: "Espèces",
  mobile_money: "Mobile Money",
  bank: "Virement",
  check: "Chèque",
};

/** Vue du module Paiements (sous-routes « Encaisser » / « Liste »). */
export type PaymentsView = "new" | "list";

/** Sous-route → vue : /dashboard/payments/new ouvre l'encaissement. */
function viewFromPath(pathname: string | null): PaymentsView {
  return lastRouteSegment(pathname) === "new" ? "new" : "list";
}

export default function PaymentsPage() {
  return (
    <Suspense fallback={null}>
      <PaymentsPageInner />
    </Suspense>
  );
}

function PaymentsPageInner() {
  const router = useRouter();
  const pathname = usePathname();
  const [page, setPage] = useState(1);
  const pageSize = 20;
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [sort, setSort] = useState<SortState>(NO_SORT);

  // Recherche différée (300 ms) + retour page 1 (lot L7)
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

  const { data: paymentsPage, isLoading: isLoadingPage } = usePaymentsPage({
    page,
    pageSize,
    q: debouncedSearch,
    sort: sort.key,
    order: sort.direction,
  });
  const payments = paymentsPage?.items ?? [];
  const total = paymentsPage?.total ?? 0;
  const { data: unpaid = [] } = useUnpaidInvoices();
  const { data: clients = [] } = useClients();
  const createPayment = useCreatePayment();
  const backToDraft = useBackToDraftPayment();
  const confirmPayment = useConfirmPayment();
  const deletePayment = useDeletePayment();
  const can = usePermission();
  const canEditPayment = can("payment:edit");
  const canDeletePayment = can("payment:delete");
  const confirm = useConfirm();

  const [invoiceId, setInvoiceId] = useState<number | null>(null);
  const [method, setMethod] = useState("cash");
  const [amount, setAmount] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<PaymentsView>(viewFromPath(pathname));

  const searchParams = useSearchParams();
  const invoiceParam = searchParams.get("invoice");
  const appliedInvoiceRef = useRef<string | null>(null);
  // La facture visée est lue à part : déjà réglée, elle n'est plus dans la
  // liste, et l'écran doit pouvoir dire pourquoi elle ne s'encaisse pas.
  const { data: targetInvoice, isError: targetMissing } = useInvoice(
    Number(invoiceParam) || 0,
  );
  const invoices = useMemo(
    () =>
      targetInvoice && !unpaid.some((i) => i.id === targetInvoice.id)
        ? [targetInvoice, ...unpaid]
        : unpaid,
    [targetInvoice, unpaid],
  );

  /**
   * Ouverture directe depuis une facture : `/dashboard/payments/new?invoice=42`.
   *
   * On attend que les factures soient chargées pour résoudre le reste dû.
   * Le paramètre n'est appliqué qu'une fois : un encaissement réussi nettoie
   * l'URL pour que le préremplissage ne se rejoue pas.
   */
  useEffect(() => {
    const resolved = targetInvoice || targetMissing || !Number(invoiceParam);
    if (!invoiceParam || !resolved) return;
    if (appliedInvoiceRef.current === invoiceParam) return;
    appliedInvoiceRef.current = invoiceParam;
    const defaults = buildPaymentDefaults(invoices, invoiceParam);
    setView("new");
    setInvoiceId(defaults.invoiceId);
    setAmount(defaults.amount);
    setMethod(defaults.method);
    setError(defaults.error);
  }, [invoiceParam, invoices, targetInvoice, targetMissing]);

  // Cascade de suppression : remise au brouillon → suppression
  const handleBackToDraft = async (p: Payment) => {
    const { confirmed } = await confirm({
      ...confirmBackToDraftOptions(p.reference),
      description:
        "Le montant sera retiré de la facture liée et son écriture comptable annulée. Vous pourrez confirmer à nouveau.",
    });
    if (!confirmed) {
      return;
    }
    try {
      await backToDraft.mutateAsync(p.id);
    } catch (err: unknown) {
      alert(apiDetail(err, "Erreur lors de la remise au brouillon"));
    }
  };

  const handleConfirmPayment = async (p: Payment) => {
    try {
      await confirmPayment.mutateAsync(p.id);
    } catch (err: unknown) {
      alert(apiDetail(err, "Erreur lors de la confirmation"));
    }
  };

  const handleDeletePayment = async (p: Payment) => {
    const { confirmed } = await confirm(
      confirmDeleteOptions(p.reference),
    );
    if (!confirmed) {
      return;
    }
    try {
      await deletePayment.mutateAsync(p.id);
    } catch (err: unknown) {
      alert(apiDetail(err, "Erreur lors de la suppression"));
    }
  };

  const handleCreate = async () => {
    setError(null);
    const inv = invoices.find((i) => i.id === invoiceId);
    if (!inv) return setError("Choisissez une facture.");
    if (amount <= 0) return setError("Montant requis.");
    try {
      await createPayment.mutateAsync({
        partner_id: inv.partner_id,
        invoice_id: inv.id,
        method,
        amount,
      });
      setInvoiceId(null);
      setAmount(0);
      if (invoiceParam) {
        // Le préremplissage ne doit pas se rejouer après un encaissement.
        appliedInvoiceRef.current = null;
        router.replace("/dashboard/payments");
      }
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setError(typeof detail === "string" ? detail : "Erreur lors de l'encaissement");
    }
  };

  const partnerName = (p: Payment) =>
    clients.find((c) => c.id === p.partner_id)?.name ?? `#${p.partner_id ?? "?"}`;

  /** Colonnes de la liste (lot L1). */
  const paymentColumns: EntityColumn<Payment>[] = [
    {
      key: "reference",
      header: "Référence",
      sortable: true,
      render: (p) => <span className="font-medium text-ink">{p.reference}</span>,
    },
    {
      key: "payment_date",
      header: "Date",
      sortable: true,
      render: (p) => <span className="text-muted">{formatDate(p.payment_date)}</span>,
    },
    { key: "partner", header: "Client", render: (p) => partnerName(p) },
    { key: "status", header: "Statut", sortable: true, render: (p) => <StatusBadge status={p.status} /> },
    { key: "method", header: "Mode", render: (p) => METHOD_LABELS[p.method] ?? p.method },
    {
      key: "amount",
      header: "Montant",
      sortable: true,
      align: "right",
      render: (p) => (
        <span className="font-semibold text-success">{formatCurrency(p.amount)}</span>
      ),
    },
  ];

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-page font-semibold leading-tight text-ink">Paiements</h1>
        <p className="text-body text-muted">Encaissements clients</p>
      </div>

      <ViewSwitcher
        value={view}
        onChange={setView}
        options={[
          { key: "new", label: "Encaisser" },
          { key: "list", label: "Liste des paiements" },
        ]}
      />

      {/* Nouveau paiement */}
      <Card className={cn("space-y-3 p-4", view !== "new" && "hidden")}>
        <h2 className="font-semibold text-ink">Encaisser un paiement</h2>
        {error && <div className="rounded-control bg-danger-soft p-3 text-body text-danger">{error}</div>}
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
          <select aria-label="Facture à encaisser"
            className="rounded-control border border-line px-3 py-2 text-body"
            value={invoiceId ?? ""}
            onChange={(e) => {
              const id = e.target.value ? Number(e.target.value) : null;
              setInvoiceId(id);
              const inv = invoices.find((i) => i.id === id);
              if (inv) setAmount(Math.max(inv.amount_total - inv.paid_amount, 0));
            }}
          >
            <option value="">— Facture —</option>
            {unpaid.map((i) => (
              <option key={i.id} value={i.id}>
                {i.reference} — reste {formatCurrency(i.amount_total - i.paid_amount)}
              </option>
            ))}
          </select>
          <select aria-label="Mode de paiement"
            className="rounded-control border border-line px-3 py-2 text-body"
            value={method}
            onChange={(e) => setMethod(e.target.value)}
          >
            <option value="cash">Espèces</option>
            <option value="mobile_money">Mobile Money</option>
            <option value="bank">Virement</option>
            <option value="check">Chèque</option>
          </select>
          <NumberInput aria-label="Montant encaissé"
            min={0}
            value={amount || ""}
            onChange={(v) => setAmount(v)}
            placeholder="Montant"
          />
          <Button onClick={handleCreate} disabled={createPayment.isPending}>
            {createPayment.isPending ? "…" : "Encaisser"}
          </Button>
        </div>
        {unpaid.length === 0 && (
          <p className="text-small text-faint">Aucune facture en attente de paiement.</p>
        )}
      </Card>

      {/* Liste — tableau unifié (lot L1) */}
      <Card className={cn("overflow-hidden p-0", view !== "list" && "hidden")}>
        <div className="p-4">
          <EntityTable<Payment>
            columns={paymentColumns}
            rows={payments}
            rowKey={(p) => p.id}
            loading={isLoadingPage}
            emptyLabel="Aucun paiement."
            onRowClick={(p) => router.push(`/dashboard/payments/${p.id}`)}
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
              <span className="text-small text-faint">
                {total} paiement{total > 1 ? "s" : ""}
              </span>
            }
            rowActions={(p) => (
              <RowActions
                label={`Actions pour le paiement ${p.reference}`}
                actions={[
                  {
                    key: "open",
                    label: "Voir le paiement",
                    icon: <Receipt className="h-4 w-4" />,
                    onSelect: () => router.push(`/dashboard/payments/${p.id}`),
                  },
                  {
                    key: "receipt",
                    label: "Imprimer le reçu",
                    icon: <Printer className="h-4 w-4" />,
                    onSelect: () =>
                      printReceipt(p.id).catch(() =>
                        alert("Impossible de générer le reçu."),
                      ),
                  },
                  {
                    key: "draft",
                    label: "Remettre au brouillon",
                    icon: <RotateCcw className="h-4 w-4" />,
                    separatorBefore: true,
                    hidden: p.status === "draft" || !canEditPayment,
                    onSelect: () => handleBackToDraft(p),
                  },
                  {
                    key: "confirm",
                    label: "Confirmer",
                    icon: <CheckCircle2 className="h-4 w-4" />,
                    hidden: !(p.status === "draft" && canEditPayment),
                    onSelect: () => handleConfirmPayment(p),
                  },
                  {
                    key: "delete",
                    label: "Supprimer",
                    icon: <Trash2 className="h-4 w-4" />,
                    danger: true,
                    separatorBefore: true,
                    hidden: !(p.status === "draft" && canDeletePayment),
                    onSelect: () => handleDeletePayment(p),
                  },
                ]}
              />
            )}
          />
        </div>
      </Card>
    </div>
  );
}
