/** Règles communes aux postes relais : alertes et rythme des échanges. */
"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Notice } from "@/components/ui/notice";
import { useSaveSetting } from "@/hooks/useSetting";
import { handleApiError } from "@/lib/api/client";
import { parseAlertDays, type RelayRules } from "@/lib/relay";

const LIMITS = {
  max_days: [1, 60],
  sync_minutes: [1, 1440],
  quote_days: [1, 730],
} as const;
type NumberKey = keyof typeof LIMITS;

const FIELDS: { key: NumberKey; label: string; hint: string }[] = [
  {
    key: "max_days",
    label: "Durée visée sans internet (jours)",
    hint: "Au-delà, le poste demande une connexion dès que possible.",
  },
  {
    key: "sync_minutes",
    label: "Relecture du serveur (minutes)",
    hint: "Les saisies du poste, elles, partent aussitôt.",
  },
  {
    key: "quote_days",
    label: "Devis emportés (jours)",
    hint: "Les brouillons sont toujours emportés, même plus anciens.",
  },
];

const inRange = (key: NumberKey, text: string) => {
  const value = Number(text);
  return Number.isInteger(value) && value >= LIMITS[key][0] && value <= LIMITS[key][1];
};

export function RelayRulesCard({ rules }: { rules: RelayRules }) {
  const save = useSaveSetting("relay_rules", "json");
  const [edited, setEdited] = useState<Record<string, string>>({});
  const text = (key: NumberKey) => edited[key] ?? String(rules[key]);
  const alertText = edited.alert_days ?? rules.alert_days.join(", ");
  const alertDays = parseAlertDays(alertText);
  const valid = alertDays !== null && FIELDS.every(({ key }) => inRange(key, text(key)));

  const change = (key: string, value: string) => {
    save.reset();
    setEdited({ ...edited, [key]: value });
  };
  const submit = () =>
    save.mutate(
      {
        alert_days: alertDays,
        ...Object.fromEntries(FIELDS.map(({ key }) => [key, Number(text(key))])),
      },
      { onSuccess: () => setEdited({}) },
    );

  return (
    <Card className="space-y-4 p-6">
      <div>
        <h2 className="text-title font-semibold text-ink">Règles des postes relais</h2>
        <p className="text-body text-muted">Elles valent pour toutes les succursales.</p>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field
          label="Alertes sans internet (jours)"
          hint="Par exemple 3, 7, 12."
          error={alertDays ? undefined : "Indiquez des jours croissants, séparés par des virgules."}
        >
          {({ id, describedBy, invalid }) => (
            <Input
              id={id}
              aria-describedby={describedBy}
              invalid={invalid}
              value={alertText}
              onChange={(event) => change("alert_days", event.target.value)}
            />
          )}
        </Field>
        {FIELDS.map(({ key, label, hint }) => (
          <Field
            key={key}
            label={label}
            hint={hint}
            error={
              inRange(key, text(key))
                ? undefined
                : `Un nombre entier de ${LIMITS[key][0]} à ${LIMITS[key][1]}.`
            }
          >
            {({ id, describedBy, invalid }) => (
              <Input
                id={id}
                inputMode="numeric"
                aria-describedby={describedBy}
                invalid={invalid}
                value={text(key)}
                onChange={(event) => change(key, event.target.value)}
              />
            )}
          </Field>
        ))}
      </div>
      <Button
        disabled={!valid || Object.keys(edited).length === 0 || save.isPending}
        onClick={submit}
      >
        {save.isPending ? "Enregistrement…" : "Enregistrer"}
      </Button>
      {save.isSuccess && <Notice tone="success">Règles enregistrées.</Notice>}
      {save.isError && <Notice tone="danger">{handleApiError(save.error).message}</Notice>}
    </Card>
  );
}
