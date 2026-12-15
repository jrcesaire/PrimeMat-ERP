"use client";
import { RowsSkeleton } from "@/components/ui/skeleton";

import { use, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, Printer, RotateCcw } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  useDeliveryNote,
  useUpdateDeliveryStatus,
  useBackToDraftDelivery,
  useDeleteDelivery,
  useReturnDelivery,
} from "@/hooks/useOperations";
import { useClients } from "@/hooks/useCRM";
import { usePermission } from "@/hooks/useAuth";
import {
  useConfirm,
  confirmBackToDraftOptions,
  confirmDeleteOptions,
} from "@/components/ui/confirm";
import { printDelivery } from "@/lib/api/pdf";
import { formatDate, StatusBadge } from "@/lib/utils";

const NEXT_STATUS: Record<string, { label: string; value: string }> = {
  draft: { label: "Confirmer", value: "pending" },
  planned: { label: "Expédier", value: "shipped" },
  shipped: { label: "Livrer", value: "delivered" },
  pending: { label: "Livrer", value: "delivered" },
  in_progress: { label: "Livrer", value: "delivered" },
  delivered: { label: "Terminer", value: "completed" },
};

export default function DeliveryDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const router = useRouter();
  const { id: idParam } = use(params);
  const id = Number(idParam) || 0;
  const { data: d, isLoading } = useDeliveryNote(id);
  const { data: clients = [] } = useClients();
  const updateStatus = useUpdateDeliveryStatus();
  const backToDraft = useBackToDraftDelivery();
  const deleteDelivery = useDeleteDelivery();
  const returnDelivery = useReturnDelivery();
  const [returnOpen, setReturnOpen] = useState(false);
  const [returnReason, setReturnReason] = useState("");
  const can = usePermission();
  const canEditDelivery = can("delivery:edit");
  const canDeleteDelivery = can("delivery:delete");
  const confirm = useConfirm();

  const handleBackToDraft = async (reference: string) => {
    const { confirmed } = await confirm(
      confirmBackToDraftOptions(
        `${reference} — Seul un BL au brouillon peut être supprimé.`,
      ),
    );
    if (!confirmed) {
      return;
    }
    try {
      await backToDraft.mutateAsync(id);
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })
        ?.response?.data?.detail;
      alert(typeof detail === "string" ? detail : "Erreur lors de la remise au brouillon");
    }
  };

  const handleDelete = async (reference: string) => {
    const { confirmed } = await confirm(
      confirmDeleteOptions(
        `${reference} — Seuls les BL en brouillon et sans paiement restant peuvent être supprimés.`,
      ),
    );
    if (!confirmed) {
      return;
    }
    try {
      await deleteDelivery.mutateAsync(id);
      router.push("/dashboard/delivery");
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })
        ?.response?.data?.detail;
      alert(typeof detail === "string" ? detail : "Erreur lors de la suppression");
    }
  };

  const handleReturn = async () => {
    try {
      await returnDelivery.mutateAsync({ deliveryId: id, reason: returnReason });
      setReturnOpen(false);
      setReturnReason("");
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })
        ?.response?.data?.detail;
      alert(
        typeof detail === "string"
          ? detail
          : "Erreur lors du retour de marchandise",
      );
    }
  };

  if (isLoading)
    return <RowsSkeleton />;
  if (!d)
    return (
      <p className="p-6 text-body text-muted">
        Bon de livraison introuvable (ou accès refusé).
      </p>
    );

  const client = clients.find((c) => c.id === d.partner_id);
  const next = NEXT_STATUS[d.status];

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <Link href="/dashboard/delivery" className="text-body text-muted hover:text-primary">
            <ArrowLeft className="mr-1 inline h-4 w-4" /> Retour aux livraisons
          </Link>
          <h1 className="mt-1 text-page font-semibold leading-tight text-ink">{d.reference}</h1>
          <p className="text-body text-muted">
            {client?.name ?? `Client #${d.partner_id}`}
            {d.order_id ? ` · Commande #${d.order_id}` : ""}
          </p>
        </div>
        <div className="flex items-center gap-2">
          {next && canEditDelivery && (
            <Button
              variant="outline"
              disabled={updateStatus.isPending}
              onClick={() =>
                updateStatus
                  .mutateAsync({ deliveryId: d.id, status: next.value })
                  .catch(() => alert("Erreur lors du changement de statut"))
              }
            >
              {next.label}
            </Button>
          )}
          {d.stock_consumed_at &&
            !d.stock_returned_at &&
            ["delivered", "completed"].includes(d.status) &&
            canEditDelivery && (
              <Button
                variant="outline"
                className="text-warning hover:bg-warning-soft"
                onClick={() => setReturnOpen(true)}
              >
                <RotateCcw className="mr-2 h-4 w-4" /> Retourner la marchandise
              </Button>
            )}
          <Button
            className="flex items-center gap-2"
            onClick={() => printDelivery(d.id)}
          >
            <Printer className="h-4 w-4" /> Imprimer
          </Button>
          {d.status !== "draft" &&
            canEditDelivery &&
            (!d.stock_consumed_at || d.stock_returned_at) && (
            <Button
              variant="outline"
              className="text-warning hover:bg-warning-soft"
              disabled={backToDraft.isPending}
              onClick={() => handleBackToDraft(d.reference)}
            >
              {backToDraft.isPending ? "Reprise…" : "Remettre au brouillon"}
            </Button>
          )}
          {d.status === "draft" && canDeleteDelivery && (
            <Button
              variant="outline"
              className="text-danger hover:bg-danger-soft"
              disabled={deleteDelivery.isPending}
              onClick={() => handleDelete(d.reference)}
            >
              {deleteDelivery.isPending ? "Suppression…" : "Supprimer"}
            </Button>
          )}
        </div>
      </div>

      <Card className="grid grid-cols-2 gap-6 p-4 sm:grid-cols-3">
        <div>
          <p className="text-small text-muted">Statut</p>
          <StatusBadge status={d.status} />
        </div>
        <div>
          <p className="text-small text-muted">Date prévue</p>
          <p className="text-body font-medium text-ink">
            {d.expected_date ? formatDate(d.expected_date) : "—"}
          </p>
        </div>
        <div>
          <p className="text-small text-muted">Livré le</p>
          <p className="text-body font-medium text-ink">
            {d.delivery_date ? formatDate(d.delivery_date) : "—"}
          </p>
        </div>
        <div>
          <p className="text-small text-muted">Stock sorti</p>
          <p className="text-body font-medium text-ink">
            {d.stock_consumed_at ? formatDate(d.stock_consumed_at) : "—"}
          </p>
        </div>
        <div>
          <p className="text-small text-muted">Retour stock</p>
          <p className="text-body font-medium text-ink">
            {d.stock_returned_at ? formatDate(d.stock_returned_at) : "—"}
          </p>
        </div>
      </Card>

      <Card className="overflow-hidden p-0">
        <table className="w-full text-body">
          <thead>
            <tr className="border-b border-line text-left text-micro uppercase tracking-[0.06em] text-muted">
              <th className="px-4 py-3">Produit</th>
              <th className="px-4 py-3 text-right">Commandé</th>
              <th className="px-4 py-3 text-right">Livré</th>
              <th className="px-4 py-3">Unité</th>
            </tr>
          </thead>
          <tbody>
            {d.lines?.map((l) => (
              <tr key={l.id} className="border-b border-line">
                <td className="px-4 py-3 font-medium text-ink">
                  {l.description ?? `Produit #${l.product_id}`}
                  {l.variant_name && (
                    <span className="ml-2 inline-block rounded border border-info/35 bg-info-soft px-1.5 py-0.5 align-middle text-tiny font-semibold text-info">
                      {l.variant_name}
                    </span>
                  )}
                </td>
                <td className="px-4 py-3 text-right">{l.quantity_ordered}</td>
                <td className="px-4 py-3 text-right font-semibold">
                  {l.quantity}
                </td>
                <td className="px-4 py-3 text-muted">{l.unit ?? "—"}</td>
              </tr>
            ))}
            {(!d.lines || d.lines.length === 0) && (
              <tr>
                <td colSpan={4} className="px-4 py-6 text-center text-body text-muted">
                  Aucune ligne.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </Card>

      <Dialog open={returnOpen} onOpenChange={setReturnOpen}>
        <DialogContent className="sm:max-w-[440px]">
          <DialogHeader>
            <DialogTitle>Retourner la marchandise</DialogTitle>
            <DialogDescription>
              Le stock sorti par ce bon sera réintégré dans ses entrepôts
              d'origine. Le retour est total et ne peut être effectué qu'une fois.
            </DialogDescription>
          </DialogHeader>
          <label className="space-y-1 text-body">
            <span className="text-small text-muted">Motif (facultatif)</span>
            <textarea
              value={returnReason}
              onChange={(event) => setReturnReason(event.target.value)}
              maxLength={300}
              rows={3}
              className="w-full rounded-control border border-line px-3 py-2 text-body"
              placeholder="Client absent, marchandise refusée, erreur de préparation…"
            />
          </label>
          <DialogFooter>
            <DialogClose asChild>
              <Button variant="outline">Annuler</Button>
            </DialogClose>
            <Button
              onClick={handleReturn}
              disabled={returnDelivery.isPending}
              className="text-warning hover:bg-warning-soft"
            >
              {returnDelivery.isPending ? "Retour…" : "Confirmer le retour"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}