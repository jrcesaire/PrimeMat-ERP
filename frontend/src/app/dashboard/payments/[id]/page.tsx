/**
 * Détail d'un paiement — lecture + reçu imprimable.
 */
"use client";
import { RowsSkeleton } from "@/components/ui/skeleton";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, Printer } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { DocumentHistoryPanel } from "@/components/documents/document-history";
import { use } from "react";
import {
  usePayment,
  useBackToDraftPayment,
  useConfirmPayment,
  useDeletePayment,
} from "@/hooks/useOperations";
import { useInvoice } from "@/hooks/useOperations";
import { useClients } from "@/hooks/useCRM";
import { usePermission } from "@/hooks/useAuth";
import {
  useConfirm,
  confirmBackToDraftOptions,
  confirmDeleteOptions,
} from "@/components/ui/confirm";
import { printReceipt } from "@/lib/api/pdf";
import { formatCurrency, formatDate, StatusBadge } from "@/lib/utils";

const METHOD_LABELS: Record<string, string> = {
  cash: "Espèces",
  mobile_money: "Mobile Money",
  bank: "Virement",
  check: "Chèque",
};

export default function PaymentDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const router = useRouter();
  const { id: idParam } = use(params);
  const id = Number(idParam) || 0;
  const { data: payment, isLoading, dataUpdatedAt } = usePayment(id);
  const { data: invoice } = useInvoice(payment?.invoice_id ?? 0);
  const { data: clients = [] } = useClients();
  const backToDraft = useBackToDraftPayment();
  const confirmPayment = useConfirmPayment();
  const deletePayment = useDeletePayment();
  const can = usePermission();
  const canEditPayment = can("payment:edit");
  const canDeletePayment = can("payment:delete");
  const confirm = useConfirm();

  const handleConfirm = async () => {
    if (!payment) return;
    try {
      await confirmPayment.mutateAsync(payment.id);
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })
        ?.response?.data?.detail;
      alert(typeof detail === "string" ? detail : "Erreur lors de la confirmation");
    }
  };

  const handleBackToDraft = async () => {
    if (!payment) return;
    const { confirmed } = await confirm({
      ...confirmBackToDraftOptions(payment.reference),
      description:
        "Le montant sera retiré de la facture liée et son écriture comptable annulée. Vous pourrez confirmer à nouveau.",
    });
    if (!confirmed) {
      return;
    }
    try {
      await backToDraft.mutateAsync(payment.id);
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })
        ?.response?.data?.detail;
      alert(
        typeof detail === "string"
          ? detail
          : "Erreur lors de la remise au brouillon"
      );
    }
  };

  const handleDelete = async () => {
    if (!payment) return;
    const { confirmed } = await confirm(confirmDeleteOptions(payment.reference));
    if (!confirmed) {
      return;
    }
    try {
      await deletePayment.mutateAsync(payment.id);
      router.push("/dashboard/payments");
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })
        ?.response?.data?.detail;
      alert(typeof detail === "string" ? detail : "Erreur lors de la suppression");
    }
  };

  if (isLoading)
    return <RowsSkeleton />;
  if (!payment)
    return (
      <p className="p-6 text-body text-muted">
        Paiement introuvable (ou accès refusé).
      </p>
    );

  const client = clients.find((c) => c.id === payment.partner_id);

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <Link href="/dashboard/payments" className="text-body text-muted hover:text-primary">
            <ArrowLeft className="mr-1 inline h-4 w-4" /> Retour aux paiements
          </Link>
          <h1 className="mt-1 text-page font-semibold leading-tight text-ink">{payment.reference}</h1>
          <p className="text-body text-muted">
            {client?.name ?? `Client #${payment.partner_id ?? "?"}`} ·{" "}
            {formatDate(payment.payment_date)}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {payment.status === "draft" && canEditPayment && (
            <Button
              size="sm"
              onClick={handleConfirm}
              disabled={confirmPayment.isPending}
              className="bg-[var(--btn-success-bg)] hover:bg-[var(--btn-success-hover)]"
            >
              {confirmPayment.isPending ? "Confirmation…" : "Confirmer"}
            </Button>
          )}
          {payment.status !== "draft" && canEditPayment && (
            <Button
              variant="outline"
              size="sm"
              onClick={handleBackToDraft}
              disabled={backToDraft.isPending}
              className="text-warning hover:bg-warning-soft"
            >
              {backToDraft.isPending ? "Reprise…" : "Remettre au brouillon"}
            </Button>
          )}
          {payment.status === "draft" && canDeletePayment && (
            <Button
              variant="outline"
              size="sm"
              onClick={handleDelete}
              disabled={deletePayment.isPending}
              className="text-danger hover:bg-danger-soft"
            >
              {deletePayment.isPending ? "Suppression…" : "Supprimer"}
            </Button>
          )}
          {payment.status !== "draft" && (
            <Button
              variant="outline"
              className="flex items-center gap-2"
              onClick={() => printReceipt(payment.id)}
            >
              <Printer className="h-4 w-4" /> Imprimer le reçu
            </Button>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-8 xl:grid-cols-[minmax(0,1fr)_22rem]">
      <div className="min-w-0 space-y-8">
      <Card className="grid grid-cols-2 gap-6 p-4 sm:grid-cols-4">
        <div>
          <p className="text-small text-muted">Statut</p>
          <StatusBadge status={payment.status} />
        </div>
        <div>
          <p className="text-small text-muted">Mode</p>
          <p className="text-body font-medium text-ink">
            {METHOD_LABELS[payment.method] ?? payment.method}
          </p>
        </div>
        <div>
          <p className="text-small text-muted">Direction</p>
          <p className="text-body font-medium text-ink">
            {payment.direction === "in" ? "Entrant" : "Sortant"}
          </p>
        </div>
        <div>
          <p className="text-small text-muted">Facture liée</p>
          <p className="text-body font-medium text-ink">
            {invoice?.reference ?? (payment.invoice_id ? `#${payment.invoice_id}` : "—")}
          </p>
        </div>
      </Card>

      <Card className="flex justify-between p-5">
        <span className="text-body text-muted">Montant</span>
        <span className="text-page font-semibold leading-tight text-success">
          {formatCurrency(payment.amount)}
        </span>
      </Card>
      </div>
      <DocumentHistoryPanel
        kind="payment"
        id={payment.id}
        version={dataUpdatedAt}
        className="max-h-[32rem] xl:sticky xl:top-6 xl:max-h-[calc(100dvh-8rem)] xl:self-start"
      />
      </div>
    </div>
  );
}