/**
 * Page Ventes — liste des devis et commandes client.
 */
"use client";
import { FormDialog } from "@/components/ui/form-dialog";
import { NumberInput } from "@/components/ui/number-input";
import { RowsSkeleton } from "@/components/ui/skeleton";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import {
  Plus,
  Sparkles,
  FileText,
  ShoppingCart,
  Printer,
  Pencil,
  ReceiptText,
  Trash2,
  Eye,
  Ban,
  Undo2,
  Search,
  X,
  ChevronLeft,
  ChevronRight,
  Upload,
} from "lucide-react";
import { Card } from "@/components/ui/card";
import { RowActions } from "@/components/shared/row-actions";
import { Button } from "@/components/ui/button";
import { ImportDialog } from "@/components/shared/import-dialog";
import { ExportButton } from "@/components/shared/export-button";
import {
  useConfirm,
  confirmBackToDraftOptions,
  confirmCancelQuoteOptions,
  confirmCloseOptions,
  confirmDeleteOptions,
  confirmPostOptions,
} from "@/components/ui/confirm";
import {
  useQuotesPage,
  useOrdersPage,
  useConfirmOrder,
  useConfirmQuote,
  useDeleteQuote,
  useDeleteOrder,
  useOrderBackToDraft,
  useCancelQuote,
  useQuoteBackToDraft,
  SALES_KEYS,
} from "@/hooks/useSales";
import {
  CreditOverrideDeclined,
  useCreditOverride,
} from "@/hooks/useCreditOverride";
import {
  useCreateInvoiceFromOrder,
  useCreateInvoiceFromQuote,
  type Invoice,
  useOrderInvoices,
} from "@/hooks/useOperations";
import type { SalesOrder } from "@/lib/types";
import { formatCurrency, formatDate, lastRouteSegment, StatusBadge } from "@/lib/utils";
import { handleApiError } from "@/lib/api/client";
import { printQuote, printOrder } from "@/lib/api/pdf";

/** Nombre de lignes par page (pagination façon Odoo). */
const PAGE_SIZE = 25;


/** Onglet du module Ventes (sous-routes « Devis » / « Commandes »). */
export type SalesTab = "quotes" | "orders";

/** Sous-route → onglet : /dashboard/sales/orders ouvre les commandes. */
function tabFromPath(pathname: string | null): SalesTab {
  return lastRouteSegment(pathname) === "orders" ? "orders" : "quotes";
}

export default function SalesPage() {
  const router = useRouter();
  const pathname = usePathname();
  const [tab, setTab] = useState<SalesTab>(tabFromPath(pathname));
  const [importOpen, setImportOpen] = useState(false);
  // Derrière une commande ouverte (/quotes/new?orderId=), la liste des commandes.
  useEffect(() => {
    if (new URLSearchParams(window.location.search).has("orderId")) setTab("orders");
  }, []);
  const confirmQuote = useConfirmQuote();
  const confirmOrder = useConfirmOrder();
  const deleteQuote = useDeleteQuote();
  const cancelQuote = useCancelQuote();
  const quoteBackToDraft = useQuoteBackToDraft();
  const deleteOrder = useDeleteOrder();
  const orderBackToDraft = useOrderBackToDraft();
  const createInvoice = useCreateInvoiceFromOrder();
  const createInvoiceFromQuote = useCreateInvoiceFromQuote();
  const queryClient = useQueryClient();
  const confirm = useConfirm();
  const withCreditOverride = useCreditOverride();

  // --- Facturation : reste à facturer par commande ---
  const [invoiceFor, setInvoiceFor] = useState<SalesOrder | null>(null);
  const { data: existingInvoices = [] } = useOrderInvoices(invoiceFor?.id);
  const remainingFor = (order: SalesOrder) =>
    Math.max(order.amount_total - (order.invoiced_total ?? 0), 0);
  /** Facturable : ni annulée, ni retournée, ni vente comptoir, avec un reste. */
  const canInvoiceOrder = (order: SalesOrder) =>
    !["cancelled", "returned"].includes(order.status) &&
    order.fulfillment_mode !== "pos" &&
    remainingFor(order) > 0;

  const handleCreateInvoice = async (p: {
    mode: "full" | "down_payment_percent" | "down_payment_fixed";
    value: number | null;
    dueDays: number;
  }) => {
    if (!invoiceFor) return;
    const inv = await createInvoice.mutateAsync({
      orderId: invoiceFor.id,
      dueDays: p.dueDays,
      mode: p.mode,
      value: p.value,
      post: false,
    });
    setInvoiceFor(null);
    router.push(`/dashboard/invoicing/${inv.id}`);
  };

  /** Parcours de vente : « Créer facture » directement depuis un devis. */
  const handleQuoteInvoice = async (quoteId: number) => {
    try {
      const res = await withCreditOverride((creditOverride) =>
        createInvoiceFromQuote.mutateAsync({ quoteId, creditOverride }),
      );
      queryClient.invalidateQueries({ queryKey: [SALES_KEYS.quotes] });
      queryClient.invalidateQueries({ queryKey: [SALES_KEYS.orders] });
      router.push(`/dashboard/invoicing/${res.invoice_id}`);
    } catch (err: unknown) {
      if (err instanceof CreditOverrideDeclined) return;
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail;
      alert(detail || "Erreur lors de la création de la facture");
    }
  };

  // --- Recherche, filtres, sélection et pagination, faits par le serveur ---
  // Filtrer sur place une liste limitée à 100 lignes rendait les documents
  // plus anciens introuvables.
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<"all" | "draft" | "confirmed" | "cancelled">("all");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<Set<number>>(new Set());

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(search.trim());
      setPage(1);
    }, 300);
    return () => clearTimeout(timer);
  }, [search]);

  const query = {
    pageSize: PAGE_SIZE,
    search: debouncedSearch,
    status: statusFilter === "all" ? null : statusFilter,
  };
  // L'onglet inactif reste en page 1 : son compteur suit les mêmes filtres.
  const { data: quotesData, isLoading: loadingQuotes } = useQuotesPage({
    ...query,
    page: tab === "quotes" ? page : 1,
  });
  const { data: ordersData, isLoading: loadingOrders } = useOrdersPage({
    ...query,
    page: tab === "orders" ? page : 1,
  });
  const quotesPage = quotesData?.items ?? [];
  const ordersPage = ordersData?.items ?? [];
  const quotesTotal = quotesData?.total ?? 0;
  const ordersTotal = ordersData?.total ?? 0;
  const isFiltered = debouncedSearch !== "" || statusFilter !== "all";

  const pageDocs = tab === "quotes" ? quotesPage : ordersPage;
  const total = tab === "quotes" ? quotesTotal : ordersTotal;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const from = (page - 1) * PAGE_SIZE + 1;
  const to = Math.min(page * PAGE_SIZE, total);

  // La sélection porte sur ce qui est visible : elle repart de zéro dès que
  // la page change, pour ne jamais agir sur des documents hors de l'écran.
  useEffect(() => {
    setSelected(new Set());
  }, [page, debouncedSearch, statusFilter]);
  // Dernière ligne d'une page supprimée : on recule d'une page.
  useEffect(() => {
    if (page > totalPages) setPage(totalPages);
  }, [page, totalPages]);

  const switchTab = (t: "quotes" | "orders") => {
    setTab(t);
    setPage(1);
    setSelected(new Set());
  };

  const toggleAllOnPage = (checked: boolean) => {
    const s = new Set(selected);
    pageDocs.forEach((d) => (checked ? s.add(d.id) : s.delete(d.id)));
    setSelected(s);
  };

  const handleConfirm = async (quoteId: number) => {
    try {
      await withCreditOverride((creditOverride) =>
        confirmQuote.mutateAsync({ quoteId, creditOverride }),
      );
      queryClient.invalidateQueries({ queryKey: [SALES_KEYS.quotes] });
      queryClient.invalidateQueries({ queryKey: [SALES_KEYS.orders] });
      setTab("orders");
    } catch (err: unknown) {
      if (err instanceof CreditOverrideDeclined) return;
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      alert(detail || "Erreur lors de la confirmation du devis");
    }
  };

  const handleConfirmOrder = async (orderId: number) => {
    try {
      await withCreditOverride((creditOverride) =>
        confirmOrder.mutateAsync({ orderId, creditOverride }),
      );
    } catch (err: unknown) {
      if (err instanceof CreditOverrideDeclined) return;
      alert(handleApiError(err).message);
    }
  };

  const handleDelete = async (quoteId: number, reference: string) => {
    const { confirmed } = await confirm(
      confirmDeleteOptions(`le devis ${reference}`),
    );
    if (!confirmed) return;
    try {
      await deleteQuote.mutateAsync(quoteId);
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      alert(detail || "Erreur lors de la suppression du devis");
    }
  };

  const handleDeleteOrder = async (orderId: number, reference: string) => {
    const { confirmed } = await confirm(
      confirmDeleteOptions(`la commande ${reference}`),
    );
    if (!confirmed) return;
    try {
      await deleteOrder.mutateAsync(orderId);
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      alert(detail || "Erreur lors de la suppression de la commande");
    }
  };

  const handleBackToDraft = async (orderId: number, reference: string) => {
    const { confirmed } = await confirm({
      ...confirmBackToDraftOptions(`la commande ${reference}`),
      description:
        "Les réservations de stock seront libérées. Vous pourrez modifier la commande puis la confirmer à nouveau.",
    });
    if (!confirmed) return;
    try {
      await orderBackToDraft.mutateAsync(orderId);
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      alert(detail || "Erreur lors de la remise au brouillon");
    }
  };

  const handleCancelQuote = async (quoteId: number, reference: string) => {
    const { confirmed } = await confirm(confirmCancelQuoteOptions(reference));
    if (!confirmed) return;
    try {
      await cancelQuote.mutateAsync(quoteId);
    } catch (err: unknown) {
      alert(handleApiError(err).message || "Annulation du devis impossible.");
    }
  };

  const handleQuoteBackToDraft = async (quoteId: number) => {
    try {
      await quoteBackToDraft.mutateAsync(quoteId);
    } catch (err: unknown) {
      alert(handleApiError(err).message || "Remise en devis impossible.");
    }
  };

  // --- Actions groupées ---
  const handleBulkConfirmQuotes = async () => {
    const targets = quotesPage.filter((q) => selected.has(q.id) && q.status === "draft");
    if (targets.length === 0) return;
    const { confirmed } = await confirm({
      ...confirmPostOptions(`${targets.length} devis`),
      description:
        "Une commande sera confirmée pour chaque devis et le stock disponible réservé. Vous pourrez ensuite la facturer.",
    });
    if (!confirmed) return;
    let ok = 0;
    const failures: string[] = [];
    for (const t of targets) {
      try {
        await confirmQuote.mutateAsync({ quoteId: t.id });
        ok++;
      } catch (err: unknown) {
        failures.push(`${t.reference} : ${handleApiError(err).message}`);
      }
    }
    setSelected(new Set());
    if (ok > 0) setTab("orders");
    alert(
      [`${ok} devis confirmé(s).`, ...(failures.length ? ["Échecs :", ...failures] : [])].join("\n"),
    );
  };

  const handleBulkDeleteQuotes = async () => {
    const targets = quotesPage.filter((q) => selected.has(q.id) && q.status === "draft");
    if (targets.length === 0) {
      alert("Seuls les devis brouillons peuvent être supprimés.");
      return;
    }
    const { confirmed: confirmedQuotes } = await confirm(
      confirmDeleteOptions(`${targets.length} devis brouillons`),
    );
    if (!confirmedQuotes) return;
    let fail = 0;
    for (const t of targets) {
      try {
        await deleteQuote.mutateAsync(t.id);
      } catch {
        fail++;
      }
    }
    setSelected(new Set());
    if (fail > 0) alert(`${fail} suppression(s) ont échoué.`);
  };

  const handleBulkDeleteOrders = async () => {
    const targets = ordersPage.filter((o) => selected.has(o.id) && o.status === "draft");
    if (targets.length === 0) {
      alert("Seules les commandes brouillons peuvent être supprimées.");
      return;
    }
    const { confirmed: confirmedOrders } = await confirm(
      confirmDeleteOptions(`${targets.length} commandes brouillons`),
    );
    if (!confirmedOrders) return;
    let fail = 0;
    for (const t of targets) {
      try {
        await deleteOrder.mutateAsync(t.id);
      } catch {
        fail++;
      }
    }
    setSelected(new Set());
    if (fail > 0) alert(`${fail} suppression(s) ont échoué.`);
  };

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-page font-semibold leading-tight text-ink">Ventes</h1>
          <p className="text-body text-muted">Devis et commandes clients</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <ExportButton
            key={tab}
            endpoint={
              tab === "quotes" ? "/sales/quotes/export" : "/sales/orders/export"
            }
            fallbackName={tab === "quotes" ? "devis" : "commandes"}
          />
          <Button
            variant="outline"
            className="flex items-center gap-2"
            onClick={() => setImportOpen(true)}
          >
            <Upload className="h-4 w-4" />
            Importer commandes
          </Button>
          <Link href="/dashboard/sales/quotes/assistant">
            <Button variant="outline" className="flex items-center gap-2">
              <Sparkles className="h-4 w-4" />
              Devis par IA
            </Button>
          </Link>
          <Link href="/dashboard/sales/quotes/new">
            <Button className="flex items-center gap-2">
              <Plus className="h-4 w-4" />
              Nouveau devis
            </Button>
          </Link>
        </div>
      </div>

      <ImportDialog
        open={importOpen}
        onClose={() => setImportOpen(false)}
        endpoint="/sales/orders/import"
        title="Importer des commandes"
        columnsHint="client, produit, quantite, prix_unitaire, remise (%), date (JJ/MM/AAAA), reference_commande (facultative : regroupe les lignes d'une même commande), description, devise"
        invalidateKeys={[SALES_KEYS.orders]}
      />

      {/* Onglets */}
      <div className="flex gap-4 border-b border-line">
        <button
          onClick={() => switchTab("quotes")}
          className={`flex items-center gap-2 border-b-2 px-4 pb-2 text-body font-medium ${
            tab === "quotes"
              ? "border-primary text-primary"
              : "border-transparent text-muted hover:text-muted"
          }`}
        >
          <FileText className="h-4 w-4" />
          Devis ({quotesTotal})
        </button>
        <button
          onClick={() => switchTab("orders")}
          className={`flex items-center gap-2 border-b-2 px-4 pb-2 text-body font-medium ${
            tab === "orders"
              ? "border-primary text-primary"
              : "border-transparent text-muted hover:text-muted"
          }`}
        >
          <ShoppingCart className="h-4 w-4" />
          Commandes ({ordersTotal})
        </button>
      </div>

      {/* Barre d'outils — recherche, filtres, pagination (façon Odoo) */}
      <div className="flex flex-wrap items-center gap-3">
        <div className="relative w-full max-w-xs">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-faint" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Rechercher : référence, client, téléphone…"
            aria-label="Rechercher par référence, client ou téléphone"
            className="h-9 w-full rounded-control border border-line bg-surface pl-9 pr-8 text-body focus:border-primary focus:outline-none focus:ring-1 focus:ring-primary"
          />
          {search && (
            <button
              onClick={() => setSearch("")}
              aria-label="Effacer la recherche"
              className="absolute right-2 top-1/2 -translate-y-1/2 text-faint hover:text-muted"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>
        <div className="flex items-center gap-1.5">
          {(
            [
              ["all", "Tous"],
              ["draft", "Brouillons"],
              ["confirmed", "Confirmés"],
              ["cancelled", "Annulés"],
            ] as const
          ).map(([value, label]) => (
            <button
              key={value}
              onClick={() => {
                setStatusFilter(value);
                setPage(1);
              }}
              className={`rounded-full px-3 py-1 text-small font-medium transition-colors ${
                statusFilter === value
                  ? "bg-primary text-white"
                  : "border border-line bg-surface text-muted hover:bg-subtle"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
        <span className="ml-auto text-small text-muted">
          {total === 0 ? "0 résultat" : `${from}–${to} / ${total}`}
        </span>
      </div>

      {/* Barre d'actions groupées */}
      {selected.size > 0 && (
        <div className="flex flex-wrap items-center gap-3 rounded-control border border-info/35 bg-info-soft px-4 py-2 text-body">
          <span className="font-medium text-info">
            {selected.size} sélectionné(s)
          </span>
          {tab === "quotes" ? (
            <>
              <Button
                size="sm"
                variant="outline"
                onClick={handleBulkConfirmQuotes}
                disabled={confirmQuote.isPending}
              >
                Confirmer la sélection
              </Button>
              <Button
                size="sm"
                variant="outline"
                className="text-danger hover:bg-danger-soft"
                onClick={handleBulkDeleteQuotes}
                disabled={deleteQuote.isPending}
              >
                Supprimer
              </Button>
            </>
          ) : (
            <Button
              size="sm"
              variant="outline"
              className="text-danger hover:bg-danger-soft"
              onClick={handleBulkDeleteOrders}
              disabled={deleteOrder.isPending}
            >
              Supprimer
            </Button>
          )}
          <button
            className="ml-auto text-small text-muted hover:text-muted"
            onClick={() => setSelected(new Set())}
          >
            Annuler la sélection
          </button>
        </div>
      )}

      {/* Devis */}
      {tab === "quotes" && (
        <Card className="overflow-hidden p-0">
          {loadingQuotes ? (
            <RowsSkeleton />
          ) : quotesTotal === 0 && !isFiltered ? (
            <div className="p-10 text-center">
              <FileText className="mx-auto mb-3 h-10 w-10 text-faint" />
              <p className="text-body text-muted">Aucun devis pour le moment.</p>
              <Link href="/dashboard/sales/quotes/new" className="mt-3 inline-block">
                <Button size="sm">Créer le premier devis</Button>
              </Link>
            </div>
          ) : quotesPage.length === 0 ? (
            <div className="p-10 text-center">
              <p className="text-body text-muted">
                Aucun devis ne correspond à la recherche ou au filtre.
              </p>
            </div>
          ) : (
            <>
            <table className="w-full text-body">
              <thead>
                <tr className="border-b border-line text-left text-micro uppercase tracking-[0.06em] text-muted">
                  <th className="px-4 py-3">
                    <input
                      type="checkbox"
                      aria-label="Tout sélectionner sur la page"
                      checked={
                        quotesPage.length > 0 &&
                        quotesPage.every((d) => selected.has(d.id))
                      }
                      onChange={(e) => toggleAllOnPage(e.target.checked)}
                    />
                  </th>
                  <th className="px-4 py-3">Référence</th>
                  <th className="px-4 py-3">Client</th>
                  <th className="px-4 py-3">Date</th>
                  <th className="px-4 py-3">Statut</th>
                  <th className="px-4 py-3 text-right">Total</th>
                  <th className="px-4 py-3">
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {quotesPage.map((q) => (
                  <tr
                    key={q.id}
                    onClick={() => router.push(`/dashboard/sales/quotes/new?id=${q.id}`)}
                    className="cursor-pointer border-b border-line hover:bg-subtle"
                  >
                    <td className="px-4 py-1" onClick={(e) => e.stopPropagation()}>
                      <label className="-ml-2 flex h-9 w-9 cursor-pointer items-center justify-center">
                      <input
                        type="checkbox"
                        aria-label={`Sélectionner ${q.reference}`}
                        checked={selected.has(q.id)}
                        onChange={(e) => {
                          e.stopPropagation();
                          const s = new Set(selected);
                          if (e.target.checked) s.add(q.id);
                          else s.delete(q.id);
                          setSelected(s);
                        }}
                        onClick={(e) => e.stopPropagation()}
                      />
                      </label>
                    </td>
                    <td className="px-4 py-3">
                      <button
                        className="-my-1 whitespace-nowrap py-1 font-medium text-ink hover:text-primary hover:underline"
                        title="Ouvrir le devis"
                        onClick={(e) => {
                          e.stopPropagation();
                          router.push(`/dashboard/sales/quotes/new?id=${q.id}`);
                        }}
                      >
                        {q.reference}
                      </button>
                    </td>
                    <td className="px-4 py-3">
                      <p className="font-medium text-ink">
                        {q.partner_name ?? `Partenaire #${q.partner_id}`}
                      </p>
                      {q.partner_phone && (
                        <p className="text-small text-muted">
                          {q.partner_phone}
                        </p>
                      )}
                    </td>
                    <td className="px-4 py-3 text-muted">{formatDate(q.quote_date)}</td>
                    <td className="px-4 py-3"><StatusBadge status={q.status} /></td>
                    <td className="px-4 py-3 text-right font-semibold">
                      {formatCurrency(q.amount_total)}
                    </td>
                    <td className="px-4 py-2 text-right" onClick={(e) => e.stopPropagation()}>
                      <div className="flex items-center justify-end gap-1">
                        {q.status === "draft" && (
                          <Button
                            size="sm"
                            variant="outline"
                            disabled={confirmQuote.isPending}
                            aria-label={`Confirmer le devis ${q.reference}`}
                            onClick={() => handleConfirm(q.id)}
                          >
                            Confirmer
                          </Button>
                        )}
                        {q.status === "confirmed" && (
                          <Button
                            size="sm"
                            variant="outline"
                            disabled={createInvoiceFromQuote.isPending}
                            aria-label={`Facturer le devis ${q.reference}`}
                            onClick={() => handleQuoteInvoice(q.id)}
                          >
                            Facturer
                          </Button>
                        )}
                        <RowActions
                          label={`Actions pour le devis ${q.reference}`}
                          actions={[
                            {
                              key: "open",
                              label: q.status === "draft" ? "Modifier" : "Voir le devis",
                              icon:
                                q.status === "draft" ? (
                                  <Pencil className="h-4 w-4" />
                                ) : (
                                  <Eye className="h-4 w-4" />
                                ),
                              onSelect: () =>
                                router.push(`/dashboard/sales/quotes/new?id=${q.id}`),
                            },
                            {
                              key: "print",
                              label: "Imprimer / PDF",
                              icon: <Printer className="h-4 w-4" />,
                              onSelect: () =>
                                printQuote(q.id).catch(() =>
                                  alert("Impossible de générer le PDF du devis."),
                                ),
                            },
                            {
                              key: "draft",
                              label: "Remettre en devis",
                              icon: <Undo2 className="h-4 w-4" />,
                              hidden: q.status !== "cancelled",
                              onSelect: () => handleQuoteBackToDraft(q.id),
                            },
                            {
                              key: "cancel",
                              label: "Annuler le devis",
                              icon: <Ban className="h-4 w-4" />,
                              danger: true,
                              separatorBefore: true,
                              hidden: q.status !== "confirmed",
                              onSelect: () => handleCancelQuote(q.id, q.reference),
                            },
                            {
                              key: "delete",
                              label: "Supprimer",
                              icon: <Trash2 className="h-4 w-4" />,
                              danger: true,
                              separatorBefore: true,
                              hidden: q.status !== "draft",
                              onSelect: () => handleDelete(q.id, q.reference),
                            },
                          ]}
                        />
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <ListPager
              from={from}
              to={to}
              total={total}
              page={page}
              totalPages={totalPages}
              onPage={setPage}
            />
            </>
          )}
        </Card>
      )}

      {/* Commandes */}
      {tab === "orders" && (
        <Card className="overflow-hidden p-0">
          {loadingOrders ? (
            <RowsSkeleton />
          ) : ordersTotal === 0 && !isFiltered ? (
            <div className="p-10 text-center">
              <ShoppingCart className="mx-auto mb-3 h-10 w-10 text-faint" />
              <p className="text-body text-muted">
                Aucune commande. Confirmez un devis pour en générer une.
              </p>
            </div>
          ) : ordersPage.length === 0 ? (
            <div className="p-10 text-center">
              <p className="text-body text-muted">
                Aucune commande ne correspond à la recherche ou au filtre.
              </p>
            </div>
          ) : (
            <>
            <table className="w-full text-body">
              <thead>
                <tr className="border-b border-line text-left text-micro uppercase tracking-[0.06em] text-muted">
                  <th className="px-4 py-3">
                    <input
                      type="checkbox"
                      aria-label="Tout sélectionner sur la page"
                      checked={
                        ordersPage.length > 0 &&
                        ordersPage.every((d) => selected.has(d.id))
                      }
                      onChange={(e) => toggleAllOnPage(e.target.checked)}
                    />
                  </th>
                  <th className="px-4 py-3">Référence</th>
                  <th className="px-4 py-3">Client</th>
                  <th className="px-4 py-3">Date</th>
                  <th className="px-4 py-3">Mode</th>
                  <th className="px-4 py-3">Statut</th>
                  <th className="px-4 py-3 text-right">Total</th>
                  <th className="px-4 py-3 text-right">Payé</th>
                  <th className="px-4 py-3">
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {ordersPage.map((o) => (
                  <tr
                    key={o.id}
                    onClick={() => router.push(`/dashboard/sales/quotes/new?orderId=${o.id}`)}
                    className="cursor-pointer border-b border-line hover:bg-subtle"
                  >
                    <td className="px-4 py-1" onClick={(e) => e.stopPropagation()}>
                      <label className="-ml-2 flex h-9 w-9 cursor-pointer items-center justify-center">
                      <input
                        type="checkbox"
                        aria-label={`Sélectionner ${o.reference}`}
                        checked={selected.has(o.id)}
                        onChange={(e) => {
                          e.stopPropagation();
                          const s = new Set(selected);
                          if (e.target.checked) s.add(o.id);
                          else s.delete(o.id);
                          setSelected(s);
                        }}
                        onClick={(e) => e.stopPropagation()}
                      />
                      </label>
                    </td>
                    <td className="px-4 py-3">
                      <button
                        className="-my-1 whitespace-nowrap py-1 font-medium text-ink hover:text-primary hover:underline"
                        title="Ouvrir la commande"
                        onClick={(e) => {
                          e.stopPropagation();
                          router.push(`/dashboard/sales/quotes/new?orderId=${o.id}`);
                        }}
                      >
                        {o.reference}
                      </button>
                    </td>
                    <td className="px-4 py-3">
                      <p className="font-medium text-ink">
                        {o.partner_name ?? `Partenaire #${o.partner_id}`}
                      </p>
                      {o.partner_phone && (
                        <p className="text-small text-muted">
                          {o.partner_phone}
                        </p>
                      )}
                    </td>
                    <td className="px-4 py-3 text-muted">{formatDate(o.order_date)}</td>
                    <td className="px-4 py-3 text-small text-muted">
                      {o.fulfillment_mode === "hybrid"
                        ? "Hybride"
                        : o.fulfillment_mode === "purchase"
                          ? "À acheter"
                          : o.fulfillment_mode === "pos"
                            ? "Comptoir"
                            : "Stock"}
                    </td>
                    <td className="px-4 py-3"><StatusBadge status={o.status} /></td>
                    <td className="px-4 py-3 text-right font-semibold">
                      {formatCurrency(o.amount_total)}
                    </td>
                    <td className="px-4 py-3 text-right text-muted">
                      {formatCurrency(o.paid_amount)}
                    </td>
                    <td className="px-4 py-2 text-right" onClick={(e) => e.stopPropagation()}>
                      <div className="flex items-center justify-end gap-1">
                        {o.status === "draft" ? (
                          <Button
                            size="sm"
                            variant="outline"
                            disabled={confirmOrder.isPending}
                            aria-label={`Confirmer la commande ${o.reference}`}
                            onClick={() => handleConfirmOrder(o.id)}
                          >
                            Confirmer
                          </Button>
                        ) : (
                          canInvoiceOrder(o) && (
                            <Button
                              size="sm"
                              variant="outline"
                              aria-label={`Facturer la commande ${o.reference}`}
                              onClick={() => setInvoiceFor(o)}
                            >
                              Facturer
                            </Button>
                          )
                        )}
                        <RowActions
                          label={`Actions pour la commande ${o.reference}`}
                          actions={[
                            {
                              key: "open",
                              label: o.status === "draft" ? "Modifier" : "Voir la commande",
                              icon:
                                o.status === "draft" ? (
                                  <Pencil className="h-4 w-4" />
                                ) : (
                                  <Eye className="h-4 w-4" />
                                ),
                              onSelect: () =>
                                router.push(`/dashboard/sales/quotes/new?orderId=${o.id}`),
                            },
                            {
                              // Une commande en brouillon reste facturable, mais
                              // la confirmer d'abord est le parcours normal.
                              key: "invoice",
                              label: "Créer une facture",
                              icon: <ReceiptText className="h-4 w-4" />,
                              hidden: o.status !== "draft" || !canInvoiceOrder(o),
                              onSelect: () => setInvoiceFor(o),
                            },
                            {
                              key: "print",
                              label: "Imprimer / PDF",
                              icon: <Printer className="h-4 w-4" />,
                              onSelect: () =>
                                printOrder(o.id).catch(() =>
                                  alert("Impossible de générer le PDF de la commande."),
                                ),
                            },
                            {
                              key: "draft",
                              label: "Remettre au brouillon",
                              icon: <Undo2 className="h-4 w-4" />,
                              hidden:
                                o.status !== "confirmed" || o.fulfillment_mode === "pos",
                              onSelect: () => handleBackToDraft(o.id, o.reference),
                            },
                            {
                              key: "delete",
                              label: "Supprimer",
                              icon: <Trash2 className="h-4 w-4" />,
                              danger: true,
                              separatorBefore: true,
                              hidden: o.status !== "draft",
                              onSelect: () => handleDeleteOrder(o.id, o.reference),
                            },
                          ]}
                        />
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <ListPager
              from={from}
              to={to}
              total={total}
              page={page}
              totalPages={totalPages}
              onPage={setPage}
            />
            </>
          )}
        </Card>
      )}

      {/* Dialogue « Créer une facture » (façon Odoo) */}
      {invoiceFor && (
        <CreateInvoiceDialog
          order={invoiceFor}
          remaining={remainingFor(invoiceFor)}
          existing={existingInvoices}
          onClose={() => setInvoiceFor(null)}
          onCreate={handleCreateInvoice}
          pending={createInvoice.isPending}
        />
      )}
    </div>
  );
}

/** Dialogue « Créer une facture » façon Odoo : totale, acompte % ou acompte fixe. */
function CreateInvoiceDialog({
  order,
  remaining,
  existing,
  onClose,
  onCreate,
  pending,
}: {
  order: SalesOrder;
  remaining: number;
  existing: Invoice[];
  onClose: () => void;
  onCreate: (p: {
    mode: "full" | "down_payment_percent" | "down_payment_fixed";
    value: number | null;
    dueDays: number;
  }) => Promise<unknown>;
  pending: boolean;
}) {
  const [mode, setMode] = useState<
    "full" | "down_payment_percent" | "down_payment_fixed"
  >("full");
  const [value, setValue] = useState("30");
  const [dueDays, setDueDays] = useState("0");
  const [error, setError] = useState<string | null>(null);

  const valueNum = parseFloat(value.replace(",", ".")) || 0;
  const preview =
    mode === "full"
      ? remaining
      : mode === "down_payment_percent"
        ? Math.min(remaining, (order.amount_total * valueNum) / 100)
        : Math.min(remaining, valueNum);

  const submit = async () => {
    setError(null);
    const v = mode === "full" ? null : valueNum;
    if (mode !== "full" && (!v || v <= 0)) {
      return setError("Saisissez une valeur positive.");
    }
    if (mode === "down_payment_percent" && v !== null && v > 100) {
      return setError("Le pourcentage doit être compris entre 0 et 100.");
    }
    try {
      await onCreate({ mode, value: v, dueDays: parseInt(dueDays, 10) || 0 });
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setError(
        typeof detail === "string" ? detail : "Erreur lors de la création de la facture",
      );
    }
  };

  return (
    <FormDialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={`Créer facture — ${order.reference}`}
      description={`Total commande : ${formatCurrency(order.amount_total)} · Reste à facturer : ${formatCurrency(remaining)}`}
      error={error}
      pending={pending}
      submitLabel="Créer le brouillon"
      onSubmit={submit}
    >
        <div className="space-y-2">
          {(
            [
              ["full", "Facture normale", "Facturation du solde restant"],
              ["down_payment_percent", "Acompte (pourcentage)", "% du total commande"],
              ["down_payment_fixed", "Acompte (montant fixe)", "Montant en devises"],
            ] as const
          ).map(([m, label, hint]) => (
            <label
              key={m}
              className={`flex cursor-pointer items-center gap-3 rounded-control border p-3 ${
                mode === m ? "border-primary bg-primary/5" : "border-line"
              }`}
            >
              <input
                type="radio"
                name="invoice-mode"
                checked={mode === m}
                onChange={() => setMode(m)}
                className="h-4 w-4 accent-primary"
              />
              <span>
                <span className="block text-body font-medium text-ink">{label}</span>
                <span className="block text-small text-muted">{hint}</span>
              </span>
            </label>
          ))}
        </div>

        {mode !== "full" && (
          <div className="mt-3">
            <label htmlFor="sales-1" className="text-small font-medium text-muted">
              {mode === "down_payment_percent" ? "Pourcentage (%)" : "Montant"}
            </label>
            <NumberInput id="sales-1"
              min="0"
              step="any"
              value={value}
              onChange={(v, raw) => setValue(raw === "" ? "" : String(v))}
              className="mt-1 w-full rounded-control border border-line px-3 py-2 text-body"
            />
            {valueNum > 0 && (
              <p className="mt-1 text-small text-muted">
                Montant de la facture : <strong>{formatCurrency(preview)}</strong>
              </p>
            )}
          </div>
        )}

        <div className="mt-3">
          <label htmlFor="sales-2" className="text-small font-medium text-muted">
            Délai de paiement (jours)
          </label>
          <NumberInput id="sales-2"
            min="0"
            value={dueDays}
            onChange={(v, raw) => setDueDays(raw === "" ? "" : String(v))}
            className="mt-1 w-full rounded-control border border-line px-3 py-2 text-body"
          />
        </div>

        {existing.length > 0 && (
          <div className="mt-3 rounded-control bg-subtle p-3 text-small text-muted">
            <p className="font-medium text-muted">Déjà facturé :</p>
            <ul className="mt-1 space-y-0.5">
              {existing.map((i) => (
                <li key={i.id}>
                  {i.reference} — {formatCurrency(i.amount_total)} ({i.status})
                </li>
              ))}
            </ul>
          </div>
        )}

    </FormDialog>
  );
}

/** Pied de pagination façon Odoo : « X–Y / total » + navigation. */
function ListPager({
  from,
  to,
  total,
  page,
  totalPages,
  onPage,
}: {
  from: number;
  to: number;
  total: number;
  page: number;
  totalPages: number;
  onPage: (p: number) => void;
}) {
  return (
    <div className="flex items-center justify-between border-t border-line px-4 py-2 text-small text-muted">
      <span>{total === 0 ? "0 résultat" : `${from}–${to} / ${total}`}</span>
      <div className="flex items-center gap-1">
        <IconAction
          title="Page précédente"
          disabled={page <= 1}
          className="text-muted hover:bg-subtle"
          onClick={() => onPage(page - 1)}
        >
          <ChevronLeft className="h-4 w-4" />
        </IconAction>
        <IconAction
          title="Page suivante"
          disabled={page >= totalPages}
          className="text-muted hover:bg-subtle"
          onClick={() => onPage(page + 1)}
        >
          <ChevronRight className="h-4 w-4" />
        </IconAction>
      </div>
    </div>
  );
}

/** Bouton d'action réduit, icône seule, avec infobulle. */
function IconAction({
  title,
  onClick,
  disabled,
  className = "",
  children,
}: {
  title: string;
  onClick: () => void;
  disabled?: boolean;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      title={title}
      aria-label={title}
      disabled={disabled}
      onClick={(e) => {
        e.stopPropagation();
        onClick();
      }}
      className={`inline-flex h-8 w-8 items-center justify-center rounded-control transition-colors disabled:cursor-not-allowed disabled:opacity-40 ${className}`}
    >
      {children}
    </button>
  );
}