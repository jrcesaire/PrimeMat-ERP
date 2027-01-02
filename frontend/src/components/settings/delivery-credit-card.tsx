/** Reste dû toléré à la livraison, par client et toutes succursales confondues. */
"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Notice } from "@/components/ui/notice";
import { NumberInput } from "@/components/ui/number-input";
import { usePermission } from "@/hooks/useAuth";
import { useSaveSetting, useSetting } from "@/hooks/useSetting";
import { handleApiError } from "@/lib/api/client";

const KEY = "delivery_credit_ceiling";

export function DeliveryCreditCard() {
  const { data } = useSetting<number | string>(KEY);
  const save = useSaveSetting(KEY, "integer");
  const canEdit = usePermission()("setting:edit");
  const [edited, setEdited] = useState<number | null>(null);

  const saved = Number(data ?? 0);
  const value = edited ?? saved;

  return (
    <Card className="space-y-4 p-6">
      <div>
        <h2 className="text-title font-semibold text-ink">Paiement à la livraison</h2>
        <p className="text-body text-muted">
          Une vente doit être soldée pour être livrée. Jusqu&apos;à ce plafond, un
          responsable peut laisser partir la marchandise.
        </p>
      </div>
      <Field
        label="Reste dû toléré par client (FCFA)"
        hint="Toutes succursales confondues. 0 : aucune exception."
        className="max-w-sm"
      >
        {({ id, describedBy }) => (
          <NumberInput
            id={id}
            aria-describedby={describedBy}
            min={0}
            value={data === undefined ? "" : value}
            disabled={!canEdit || data === undefined || save.isPending}
            onChange={(next) => {
              save.reset();
              setEdited(next);
            }}
          />
        )}
      </Field>
      {canEdit && (
        <Button
          disabled={value === saved || save.isPending}
          onClick={() => save.mutate(value, { onSuccess: () => setEdited(null) })}
        >
          {save.isPending ? "Enregistrement…" : "Enregistrer le plafond"}
        </Button>
      )}
      {save.isSuccess && <Notice tone="success">Plafond enregistré.</Notice>}
      {save.isError && <Notice tone="danger">{handleApiError(save.error).message}</Notice>}
    </Card>
  );
}
