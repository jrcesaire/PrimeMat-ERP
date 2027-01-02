/**
 * Composition des numéros émis sans internet par le poste relais d'une
 * succursale. Ils se distinguent toujours de ceux du serveur.
 */
"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Notice } from "@/components/ui/notice";
import { Switch } from "@/components/ui/switch";
import { usePermission } from "@/hooks/useAuth";
import { useSaveSetting, useSetting } from "@/hooks/useSetting";
import { handleApiError } from "@/lib/api/client";

const KEY = "doc_numbering_offline";

interface OfflineRule {
  prefix?: string;
  user_code?: boolean;
  suffix_type?: string;
}

interface OfflineNumbering {
  marker?: string;
  quote?: OfflineRule;
  invoice?: OfflineRule;
}

const code = (text: string, length: number) =>
  text.toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, length);

export function OfflineNumberingCard() {
  const { data } = useSetting<OfflineNumbering>(KEY);
  const save = useSaveSetting(KEY, "json");
  const canEdit = usePermission()("setting:edit");
  const [edited, setEdited] = useState<OfflineNumbering | null>(null);
  if (!data) return null;

  const rules = edited ?? data;
  const change = (patch: OfflineNumbering) => {
    save.reset();
    setEdited({ ...rules, ...patch });
  };
  const missing = !rules.marker || !rules.invoice?.prefix;

  return (
    <Card className="space-y-4 p-6">
      <div>
        <h2 className="text-title font-semibold text-ink">Numéros sans internet</h2>
        <p className="text-body text-muted">
          Pendant une coupure, le poste relais d&apos;une succursale numérote à part.
          L&apos;exemple de chaque document figure dans la liste ci-dessus.
        </p>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field
          label="Préfixe des factures"
          hint="Une série distincte, sans trou dans celle du serveur."
        >
          {({ id, describedBy }) => (
            <Input
              id={id}
              aria-describedby={describedBy}
              value={rules.invoice?.prefix ?? ""}
              disabled={!canEdit}
              onChange={(event) =>
                change({
                  invoice: { ...rules.invoice, prefix: code(event.target.value, 6) },
                })
              }
            />
          )}
        </Field>
        <Field
          label="Marque des autres documents"
          hint="Ajoutée au code de la succursale : commandes, bons, reçus."
        >
          {({ id, describedBy }) => (
            <Input
              id={id}
              aria-describedby={describedBy}
              value={rules.marker ?? ""}
              disabled={!canEdit}
              onChange={(event) => change({ marker: code(event.target.value, 2) })}
            />
          )}
        </Field>
      </div>
      <label className="flex items-center gap-2 text-body text-ink">
        <Switch
          checked={rules.quote?.user_code ?? false}
          disabled={!canEdit}
          onCheckedChange={(user_code) => change({ quote: { ...rules.quote, user_code } })}
          label="Porter le code de l'utilisateur sur les devis"
        />
        Porter le code de l&apos;utilisateur sur les devis
      </label>
      {canEdit && (
        <Button
          disabled={!edited || missing || save.isPending}
          onClick={() => save.mutate(rules, { onSuccess: () => setEdited(null) })}
        >
          {save.isPending ? "Enregistrement…" : "Enregistrer"}
        </Button>
      )}
      {save.isSuccess && <Notice tone="success">Numéros sans internet enregistrés.</Notice>}
      {save.isError && <Notice tone="danger">{handleApiError(save.error).message}</Notice>}
    </Card>
  );
}
