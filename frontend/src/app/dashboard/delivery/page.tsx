/**
 * Page Livraison — bons de livraison, planning, impression.
 */
"use client";
import { RowsSkeleton } from "@/components/ui/skeleton";

import { useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { CalendarClock, Pencil } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { ExportButton } from "@/components/shared/export-button";
import { ViewSwitcher } from "@/components/shared/view-switcher";
import {
  useDeliveryNotes,
  useCreateDeliveryFromOrder,
  useUpdateDeliveryStatus,
  useBackToDraftDelivery,
  useDeleteDelivery,
} from "@/hooks/useOperations";
import { useUpdateDeliverySchedule } from "@/hooks/usePlannedDeliveries";
import { useConfirmedOrders } from "@/hooks/useSales";
import { useClients } from "@/hooks/useCRM";
import { usePermission } from "@/hooks/useAuth";
import { useConfirm } from "@/components/ui/confirm";
import {
  confirmBackToDraftOptions,
  confirmDeleteOptions,
} from "@/components/ui/confirm";
import { printDelivery } from "@/lib/api/pdf";
import { cn, formatDate, lastRouteSegment, StatusBadge } from "@/lib/utils";

const NEXT_STATUS: Record<string, { label: string; value: string }> = {
  draft: { label: "Confirmer", value: "pending" },
  planned: { label: "Expédier", value: "shipped" },
  shipped: { label: "Livrer", value: "delivered" },
  pending: { label: "Livrer", value: "delivered" },
  in_progress: { label: "Livrer", value: "delivered" },
  delivered: { label: "Terminer", value: "completed" },
};

/** Vue du module Livraison (sous-routes « Créer » / « Liste »). */
export type DeliveryView = "new" | "list";

/** Sous-route → vue : /dashboard/delivery/new ouvre la création. */
function viewFromPath(pathname: string | null): DeliveryView {
  return lastRouteSegment(pathname) === "new" ? "new" : "list";
}

export default function DeliveryPage() {
  const router = useRouter();
  const pathname = usePathname();
  const { data: deliveries = [], isLoading } = useDeliveryNotes();
  const { data: orders = [] } = useConfirmedOrders();
  const { data: clients = [] } = useClients();
  const createDelivery = useCreateDeliveryFromOrder();
  const updateStatus = useUpdateDeliveryStatus();
  const backToDraft = useBackToDraftDelivery();
  const deleteDelivery = useDeleteDelivery();
  const can = usePermission();
  const canEditDelivery = can("delivery:edit");
  const canDeleteDelivery = can("delivery:delete");
  const confirm = useConfirm();

  const [orderId, setOrderId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<DeliveryView>(viewFromPath(pathname));

  // Édition de la date prévue : date choisie, ou « à préciser » (null).
  const updateSchedule = useUpdateDeliverySchedule();
  const [editingDateId, setEditingDateId] = useState<number | null>(null);
  const [draftDate, setDraftDate] = useState("");

  const handleSaveDate = async (
    deliveryId: number,
    expectedDate: string | null,
  ) => {
    try {
      await updateSchedule.mutateAsync({ deliveryId, expectedDate });
      setEditingDateId(null);
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })
        ?.response?.data?.detail;
      alert(
        typeof detail === "string" ? detail : "Date de livraison non enregistrée",
      );
    }
  };

  // La date d'un bon livré, complété ou annulé n'est plus modifiable.
  const canReschedule = (status: string) =>
    canEditDelivery && !["delivered", "completed", "cancelled"].includes(status);


  const handleBackToDraft = async (reference: string, deliveryId: number) => {
    const { confirmed } = await confirm(
      confirmBackToDraftOptions(
        `${reference} — Seul un BL au brouillon peut être supprimé.`,
      ),
    );
    if (!confirmed) {
      return;
    }
    try {
      await backToDraft.mutateAsync(deliveryId);
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })
        ?.response?.data?.detail;
      alert(typeof detail === "string" ? detail : "Erreur lors de la remise au brouillon");
    }
  };

  const handleDeleteDelivery = async (reference: string, deliveryId: number) => {
    const { confirmed } = await confirm(
      confirmDeleteOptions(
        `${reference} — Seuls les BL en brouillon et sans paiement restant peuvent être supprimés.`,
      ),
    );
    if (!confirmed) {
      return;
    }
    try {
      await deleteDelivery.mutateAsync(deliveryId);
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })
        ?.response?.data?.detail;
      alert(typeof detail === "string" ? detail : "Erreur lors de la suppression");
    }
  };

  const clientName = (id: number) =>
    clients.find((c) => c.id === id)?.name ?? `#${id}`;

  // Commandes confirmées sans bon de livraison
  const deliverable = orders.filter(
    (o) =>
      o.status === "confirmed" &&
      o.fulfillment_mode !== "pos" &&
      !deliveries.some((d) => d.order_id === o.id),
  );

  const handleCreate = async () => {
    setError(null);
    if (!orderId) return setError("Choisissez une commande.");
    try {
      await createDelivery.mutateAsync({ order_id: orderId });
      setOrderId(null);
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setError(typeof detail === "string" ? detail : "Erreur lors de la création");
    }
  };

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-page font-semibold leading-tight text-ink">Livraison</h1>
          <p className="text-body text-muted">Bons de livraison</p>
        </div>
        <ExportButton
          endpoint="/delivery/notes/export"
          fallbackName="livraisons"
        />
      </div>

      <ViewSwitcher
        value={view}
        onChange={setView}
        options={[
          { key: "new", label: "Créer un bon de livraison" },
          { key: "list", label: "Liste des bons" },
        ]}
      />

      {/* Créer depuis commande */}
      <Card className={cn("space-y-3 p-4", view !== "new" && "hidden")}>
        <h2 className="font-semibold text-ink">Préparer une livraison</h2>
        {error && <div className="rounded-control bg-danger-soft p-3 text-body text-danger">{error}</div>}
        <div className="flex flex-wrap items-center gap-2">
          <select aria-label="Commande à livrer"
            className="min-w-64 rounded-control border border-line px-3 py-2 text-body"
            value={orderId ?? ""}
            onChange={(e) => setOrderId(e.target.value ? Number(e.target.value) : null)}
          >
            <option value="">— Commande confirmée —</option>
            {deliverable.map((o) => (
              <option key={o.id} value={o.id}>
                {o.reference} — {clientName(o.partner_id)}
              </option>
            ))}
          </select>
          <Button onClick={handleCreate} disabled={createDelivery.isPending}>
            {createDelivery.isPending ? "Création…" : "Créer le bon de livraison"}
          </Button>
          {deliverable.length === 0 && (
            <p className="text-small text-faint">Aucune commande en attente de livraison.</p>
          )}
        </div>
      </Card>

      {/* Liste */}
      <Card className={cn("overflow-hidden p-0", view !== "list" && "hidden")}>
        {isLoading ? (
          <RowsSkeleton />
        ) : deliveries.length === 0 ? (
          <p className="p-10 text-center text-body text-muted">
            Aucun bon de livraison.
          </p>
        ) : (
          <table className="w-full text-body">
            <thead>
              <tr className="border-b border-line text-left text-micro uppercase tracking-[0.06em] text-muted">
                <th className="px-4 py-3">Référence</th>
                <th className="px-4 py-3">Client</th>
                <th className="px-4 py-3">Statut</th>
                <th className="px-4 py-3">Date prévue</th>
                <th className="px-4 py-3"></th>
              </tr>
            </thead>
            <tbody>
              {deliveries.map((d) => {
                const next = NEXT_STATUS[d.status];
                return (
                  <tr
                    key={d.id}
                    onClick={() => router.push(`/dashboard/delivery/${d.id}`)}
                    className="cursor-pointer border-b border-line hover:bg-subtle"
                  >
                    <td className="px-4 py-3 font-medium text-ink">
                      <span className="hover:text-primary hover:underline">
                        {d.reference}
                      </span>
                      {/* Livraison planifiée par l'encaissement d'une facture. */}
                      {d.is_planned && (
                        <span
                          title={
                            d.source_invoice_reference
                              ? `Planifiée après encaissement de ${d.source_invoice_reference}`
                              : "Planifiée après encaissement d'une facture"
                          }
                          className="ml-2 inline-flex items-center gap-1 rounded-chip bg-primary-soft px-2 py-0.5 text-micro font-medium text-primary"
                        >
                          <CalendarClock className="h-3 w-3" />
                          Prévue
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3">{clientName(d.partner_id)}</td>
                    <td className="px-4 py-3"><StatusBadge status={d.status} /></td>
                    <td className="px-4 py-3 text-muted">
                      {editingDateId === d.id ? (
                        <div
                          className="flex flex-wrap items-center gap-1"
                          onClick={(event) => event.stopPropagation()}
                        >
                          <input
                            type="date"
                            autoFocus
                            value={draftDate}
                            disabled={updateSchedule.isPending}
                            onChange={(event) => setDraftDate(event.target.value)}
                            aria-label={`Date de livraison prévue pour ${d.reference}`}
                            className="rounded-control border border-line bg-canvas px-2 py-1 text-tiny text-ink"
                          />
                          <button
                            type="button"
                            disabled={updateSchedule.isPending || !draftDate}
                            onClick={() => handleSaveDate(d.id, draftDate)}
                            className="rounded-control bg-primary-soft px-2 py-1 text-micro font-medium text-primary disabled:opacity-50"
                          >
                            OK
                          </button>
                          <button
                            type="button"
                            disabled={updateSchedule.isPending}
                            onClick={() => handleSaveDate(d.id, null)}
                            title="Laisser la date « à préciser »"
                            className="rounded-control bg-subtle px-2 py-1 text-micro text-muted hover:text-ink disabled:opacity-50"
                          >
                            À préciser
                          </button>
                          <button
                            type="button"
                            onClick={() => setEditingDateId(null)}
                            aria-label="Annuler"
                            className="px-1 text-micro text-faint hover:text-ink"
                          >
                            ✕
                          </button>
                        </div>
                      ) : (
                        <span className="inline-flex items-center gap-2">
                          <span className={cn(!d.expected_date && "italic")}>
                            {d.expected_date
                              ? formatDate(d.expected_date)
                              : "À préciser"}
                          </span>
                          {canReschedule(d.status) && (
                            <button
                              type="button"
                              title="Modifier la date prévue"
                              aria-label={`Modifier la date prévue de ${d.reference}`}
                              onClick={(event) => {
                                event.stopPropagation();
                                setDraftDate(d.expected_date ?? "");
                                setEditingDateId(d.id);
                              }}
                              className="inline-flex h-6 w-6 items-center justify-center rounded-control text-faint hover:bg-subtle hover:text-ink"
                            >
                              <Pencil className="h-3 w-3" />
                            </button>
                          )}
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center justify-end gap-1">
                        {next && canEditDelivery && (
                          <Button
                            size="sm"
                            variant="outline"
                            disabled={updateStatus.isPending}
                            onClick={(e) => {
                              e.stopPropagation();
                              updateStatus
                                .mutateAsync({ deliveryId: d.id, status: next.value })
                                .catch(() => alert("Erreur changement de statut"));
                            }}
                          >
                            {next.label}
                          </Button>
                        )}
                        {d.status !== "draft" && canEditDelivery && (
                          <Button
                            size="sm"
                            variant="outline"
                            className="text-warning hover:bg-warning-soft"
                            disabled={backToDraft.isPending}
                            onClick={(e) => {
                              e.stopPropagation();
                              handleBackToDraft(d.reference, d.id);
                            }}
                          >
                            Brouillon
                          </Button>
                        )}
                        {d.status === "draft" && canDeleteDelivery && (
                          <button
                            title={`Supprimer ${d.reference}`}
                            aria-label={`Supprimer ${d.reference}`}
                            disabled={deleteDelivery.isPending}
                            onClick={(e) => {
                              e.stopPropagation();
                              handleDeleteDelivery(d.reference, d.id);
                            }}
                            className="inline-flex h-8 w-8 items-center justify-center rounded-control text-danger hover:bg-danger-soft disabled:opacity-50"
                          >
                            🗑
                          </button>
                        )}
                        <button
                          title={`Imprimer le bon ${d.reference}`}
                          aria-label={`Imprimer le bon ${d.reference}`}
                          onClick={(e) => {
                            e.stopPropagation();
                            printDelivery(d.id).catch(() =>
                              alert("Impossible de générer le PDF.")
                            );
                          }}
                          className="inline-flex h-8 w-8 items-center justify-center rounded-control text-muted hover:bg-subtle"
                        >
                          🖨
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </Card>
    </div>
  );
}
