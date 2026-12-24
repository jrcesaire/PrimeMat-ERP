/**
 * Choix des produits et du fournisseur avant l'édition du PDF d'un bon de
 * commande.
 *
 * Le bon enregistré n'est jamais modifié : on peut donc rouvrir la fenêtre et
 * éditer un second PDF pour un autre fournisseur, avec d'autres produits.
 */
"use client";

import { useState } from "react";

import { Field } from "@/components/ui/field";
import { FormDialog } from "@/components/ui/form-dialog";
import { Select } from "@/components/ui/select";
import { useSuppliers } from "@/hooks/usePurchases";
import { handleApiError } from "@/lib/api/client";
import { printPurchaseOrder } from "@/lib/api/pdf";
import type { PurchaseOrder } from "@/lib/types";
import { formatNumber } from "@/lib/utils";

interface PurchaseOrderPdfDialogProps {
  order: PurchaseOrder;
  onClose: () => void;
}

export function PurchaseOrderPdfDialog({ order, onClose }: PurchaseOrderPdfDialogProps) {
  const { data: suppliers = [] } = useSuppliers();
  const [excluded, setExcluded] = useState<Set<number>>(new Set());
  const [supplierId, setSupplierId] = useState(String(order.supplier_id ?? ""));
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  const included = order.lines.filter((line) => !excluded.has(line.id));
  const allIncluded = included.length === order.lines.length;

  const toggle = (id: number) =>
    setExcluded((current) => {
      const next = new Set(current);
      if (!next.delete(id)) next.add(id);
      return next;
    });

  const generate = async () => {
    setError(null);
    setPending(true);
    try {
      await printPurchaseOrder(order.id, {
        lineIds: allIncluded ? undefined : included.map((line) => line.id),
        supplierId: supplierId ? Number(supplierId) : undefined,
      });
      onClose();
    } catch (err) {
      setError(handleApiError(err).message || "Impossible de générer le PDF.");
    } finally {
      setPending(false);
    }
  };

  return (
    <FormDialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={`Bon de commande ${order.number}`}
      description="Choisissez ce que contiendra le PDF. Il est édité sans prix, et le bon enregistré garde tous ses produits."
      error={error}
      pending={pending}
      submitLabel="Générer le PDF"
      submitDisabled={included.length === 0}
      onSubmit={generate}
    >
      <Field
        label="Fournisseur"
        hint="Facultatif. Pour répartir la commande, éditez un PDF par fournisseur."
      >
        {({ id, describedBy }) => (
          <Select
            id={id}
            aria-describedby={describedBy}
            value={supplierId}
            onChange={(event) => setSupplierId(event.target.value)}
          >
            <option value="">— Aucun —</option>
            {suppliers
              .filter((supplier) => supplier.is_active || supplier.id === order.supplier_id)
              .map((supplier) => (
                <option key={supplier.id} value={supplier.id}>
                  {supplier.name}
                </option>
              ))}
          </Select>
        )}
      </Field>

      <fieldset>
        <legend className="mb-2 text-body font-medium text-ink">
          Produits à inclure ({included.length} sur {order.lines.length})
        </legend>
        <div className="divide-y divide-line rounded-control border border-line">
          <label className="flex min-h-10 cursor-pointer items-center gap-3 bg-subtle px-3 py-2 text-body text-ink">
            <input
              type="checkbox"
              checked={allIncluded}
              ref={(input) => {
                if (input) input.indeterminate = !allIncluded && included.length > 0;
              }}
              onChange={() =>
                setExcluded(new Set(allIncluded ? order.lines.map((line) => line.id) : []))
              }
            />
            Tous les produits
          </label>
          {order.lines.map((line) => (
            <label
              key={line.id}
              className="flex min-h-10 cursor-pointer items-center gap-3 px-3 py-2 text-body hover:bg-subtle"
            >
              <input
                type="checkbox"
                checked={!excluded.has(line.id)}
                onChange={() => toggle(line.id)}
              />
              <span className="min-w-0 flex-1 text-ink">
                {line.description ?? `Ligne ${line.id}`}
              </span>
              <span className="shrink-0 tabular-nums text-muted">
                {formatNumber(line.quantity, 2)} {line.unit ?? ""}
              </span>
            </label>
          ))}
        </div>
      </fieldset>
    </FormDialog>
  );
}
