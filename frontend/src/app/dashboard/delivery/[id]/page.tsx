"use client";
import { RowsSkeleton } from "@/components/ui/skeleton";

import { use } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, Printer } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import {
  useDeliveryNote,
  useUpdateDeliveryStatus,
  useBackToDraftDelivery,
  useDeleteDelivery,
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
          <Button
            className="flex items-center gap-2"
            onClick={() => printDelivery(d.id)}
          >
            <Printer className="h-4 w-4" /> Imprimer
          </Button>
          {d.status !== "draft" && canEditDelivery && (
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
          <p className="text-small text-muted">Expédié</p>
          <p className="text-body font-medium text-ink">
            {d.shipped_date ? formatDate(d.shipped_date) : "—"}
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
                  {l.quantity_delivered}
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
    </div>
  );
}