"use client";
import { RowsSkeleton } from "@/components/ui/skeleton";

import { use, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, Printer, RotateCcw } from "lucide-react";
import { NumberInput } from "@/components/ui/number-input";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { DocumentHistoryPanel } from "@/components/documents/document-history";
import { FormScreen } from "@/components/ui/form-screen";
import {
  useDeliveryCredit,
  useDeliveryNote,
  useBackToDraftDelivery,
  useDeleteDelivery,
  useReturnDelivery,
} from "@/hooks/useOperations";
import { useClients } from "@/hooks/useCRM";
import { usePermission } from "@/hooks/useAuth";
import { useDeliver } from "@/hooks/useDeliver";
import {
  useConfirm,
  confirmBackToDraftOptions,
  confirmDeleteOptions,
} from "@/components/ui/confirm";
import { printDelivery } from "@/lib/api/pdf";
import { formatCurrency, formatDate, StatusBadge } from "@/lib/utils";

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
  const { data: d, isLoading, dataUpdatedAt } = useDeliveryNote(id);
  const undelivered =
    !!d && !["delivered", "completed", "cancelled"].includes(d.status);
  const { data: credit } = useDeliveryCredit(id, undelivered);
  const { data: clients = [] } = useClients();
  const deliver = useDeliver();
  const backToDraft = useBackToDraftDelivery();
  const deleteDelivery = useDeleteDelivery();
  const returnDelivery = useReturnDelivery();
  const [returnOpen, setReturnOpen] = useState(false);
  const [returnError, setReturnError] = useState<string | null>(null);
  const [returnReason, setReturnReason] = useState("");
  const [returnQuantities, setReturnQuantities] = useState<
    Record<number, string>
  >({});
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
    setReturnError(null);
    const lines = Object.entries(returnQuantities)
      .map(([lineId, value]) => ({
        line_id: Number(lineId),
        quantity: Number(value),
      }))
      .filter((line) => Number.isFinite(line.quantity) && line.quantity > 0);
    if (lines.length === 0) {
      setReturnError("Indiquez au moins une quantité à retourner.");
      return;
    }
    try {
      await returnDelivery.mutateAsync({ deliveryId: id, reason: returnReason, lines });
      setReturnOpen(false);
      setReturnReason("");
      setReturnQuantities({});
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })
        ?.response?.data?.detail;
      setReturnError(
        typeof detail === "string"
          ? detail
          : "Erreur lors du retour de marchandise",
      );
    }
  };

  const openReturn = () => {
    const quantities: Record<number, string> = {};
    for (const line of d?.lines ?? []) {
      const remaining =
        Number(line.quantity ?? 0) - Number(line.quantity_returned ?? 0);
      if (remaining > 0) {
        quantities[line.id] = String(remaining);
      }
    }
    setReturnQuantities(quantities);
    setReturnError(null);
    setReturnOpen(true);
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
              disabled={deliver.isPending}
              onClick={() => void deliver.advance(d.id, next.value)}
            >
              {next.label}
            </Button>
          )}
          {!d.stock_returned_at &&
            ["delivered", "completed"].includes(d.status) &&
            canEditDelivery && (
              <Button
                variant="outline"
                className="text-warning hover:bg-warning-soft"
                onClick={openReturn}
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
            ((!d.stock_consumed_at && (d.returns?.length ?? 0) === 0) ||
              d.stock_returned_at) &&
            !(d.returns ?? []).some((item) => item.credit_note_id) && (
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

      <div className="grid grid-cols-1 gap-8 xl:grid-cols-[minmax(0,1fr)_22rem]">
      <div className="min-w-0 space-y-8">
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
        {undelivered && credit && (
          <div>
            <p className="text-small text-muted">Reste à payer</p>
            <p
              className={`text-body font-medium tabular-nums ${
                credit.due > 0 ? "text-warning" : "text-success"
              }`}
            >
              {credit.due > 0 ? formatCurrency(credit.due) : "Soldé"}
            </p>
            {credit.other_due > 0 && (
              <p className="text-small tabular-nums text-muted">
                et {formatCurrency(credit.other_due)} déjà livrés et impayés
              </p>
            )}
          </div>
        )}
      </Card>

      <Card className="overflow-hidden p-0">
        <table className="w-full text-body">
          <thead>
            <tr className="border-b border-line text-left text-micro uppercase tracking-[0.06em] text-muted">
              <th className="px-4 py-3">Produit</th>
              <th className="px-4 py-3 text-right">Commandé</th>
              <th className="px-4 py-3 text-right">Livré</th>
              <th className="px-4 py-3 text-right">Retourné</th>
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
                <td className="px-4 py-3 text-right text-muted">
                  {l.quantity_returned ?? 0}
                </td>
                <td className="px-4 py-3 text-muted">{l.unit ?? "—"}</td>
              </tr>
            ))}
            {(!d.lines || d.lines.length === 0) && (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-center text-body text-muted">
                  Aucune ligne.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </Card>

      {(d.returns?.length ?? 0) > 0 && (
        <Card className="overflow-hidden p-0">
          <div className="border-b border-line px-4 py-3 text-body font-semibold text-ink">
            Retours enregistrés
          </div>
          <table className="w-full text-body">
            <thead>
              <tr className="border-b border-line text-left text-micro uppercase tracking-[0.06em] text-muted">
                <th className="px-4 py-2">Date</th>
                <th className="px-4 py-2">Motif</th>
                <th className="px-4 py-2">Avoir</th>
                <th className="px-4 py-2 text-right">Montant TTC</th>
              </tr>
            </thead>
            <tbody>
              {(d.returns ?? []).map((returned) => (
                <tr key={returned.id} className="border-b border-line last:border-0">
                  <td className="px-4 py-2 text-muted">
                    {formatDate(returned.returned_at)}
                  </td>
                  <td className="px-4 py-2 text-ink">
                    {returned.reason || "—"}
                  </td>
                  <td className="px-4 py-2 text-muted">
                    {returned.credit_note_reference || "—"}
                  </td>
                  <td className="px-4 py-2 text-right tabular-nums text-ink">
                    {formatCurrency(returned.amount_total)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}

      </div>
      <DocumentHistoryPanel
        kind="delivery"
        id={d.id}
        version={dataUpdatedAt}
        className="max-h-[32rem] xl:sticky xl:top-6 xl:max-h-[calc(100dvh-8rem)] xl:self-start"
      />
      </div>

      <FormScreen
        open={returnOpen}
        onOpenChange={setReturnOpen}
        title="Retourner la marchandise"
        description="Indiquez les quantités reprises. Le stock est réintégré dans ses entrepôts d'origine et un avoir client est généré lorsque la facture est rattachable."
        size="lg"
        error={returnError}
        pending={returnDelivery.isPending}
        submitLabel="Confirmer le retour"
        // Une quantité validée au clavier ne doit pas engager le stock.
        submitOnEnter={false}
        onSubmit={handleReturn}
      >
          <div className="overflow-x-auto rounded-control border border-line">
            <table className="w-full text-body">
              <thead>
                <tr className="border-b border-line text-left text-micro uppercase tracking-[0.06em] text-muted">
                  <th className="px-3 py-2">Produit</th>
                  <th className="px-3 py-2 text-right">Livré</th>
                  <th className="px-3 py-2 text-right">À retourner</th>
                </tr>
              </thead>
              <tbody>
                {(d.lines ?? []).map((line) => {
                  const remaining =
                    Number(line.quantity ?? 0) -
                    Number(line.quantity_returned ?? 0);
                  if (remaining <= 0) return null;
                  return (
                    <tr key={line.id} className="border-b border-line last:border-0">
                      <td className="px-3 py-2 text-ink">
                        {line.description ?? `Produit #${line.product_id}`}
                      </td>
                      <td className="px-3 py-2 text-right text-muted">
                        {line.quantity}
                        {Number(line.quantity_returned ?? 0) > 0 && (
                          <span className="block text-small">
                            dont {line.quantity_returned} déjà retourné(s)
                          </span>
                        )}
                      </td>
                      <td className="flex justify-end px-3 py-2">
                        <NumberInput aria-label="Quantité retournée"
                          className="w-24 rounded-control border border-line px-2 py-1 text-right text-body"
                          min="0"
                          max={String(remaining)}
                          step="any"
                          value={returnQuantities[line.id] ?? ""}
                          onChange={(value, raw) =>
                            setReturnQuantities((previous) => ({
                              ...previous,
                              [line.id]: raw === "" ? "" : String(value),
                            }))
                          }
                        />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <label className="block space-y-1 text-body">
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
      </FormScreen>
    </div>
  );
}