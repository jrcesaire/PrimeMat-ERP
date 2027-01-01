/**
 * Nombre de chiffres des comptes du plan et des comptes de tiers.
 *
 * Le serveur renumérote l'existant ; il refuse si deux comptes se confondraient.
 */
"use client";

import { useState } from "react";
import { AxiosError } from "axios";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useConfirm } from "@/components/ui/confirm";
import { Field } from "@/components/ui/field";
import { Notice } from "@/components/ui/notice";
import { Select } from "@/components/ui/select";
import { useChangeAccountNumbering, type ChartSettings } from "@/hooks/useOHADA";
import {
  ACCOUNT_DIGITS,
  customerCapacity,
  exampleAccount,
  exampleCustomerAccount,
} from "@/lib/account-numbering";

export function AccountNumberingCard({
  chart,
  canEdit,
}: {
  chart: ChartSettings;
  canEdit: boolean;
}) {
  const change = useChangeAccountNumbering();
  const confirm = useConfirm();
  const [picked, setPicked] = useState<{ general?: number; partner?: number }>({});
  const [notice, setNotice] = useState<{
    tone: "success" | "danger";
    text: string;
  } | null>(null);

  const general = picked.general ?? chart.account_digits;
  const partner = picked.partner ?? chart.partner_account_digits;
  const dirty =
    general !== chart.account_digits || partner !== chart.partner_account_digits;

  const apply = async () => {
    setNotice(null);
    const { confirmed } = await confirm({
      title: "Renuméroter les comptes ?",
      description:
        (general === chart.account_digits
          ? ""
          : `Comptes du plan : ${chart.account_digits} → ${general} chiffres. `) +
        (partner === chart.partner_account_digits
          ? ""
          : `Comptes des tiers : ${chart.partner_account_digits} → ${partner} chiffres. `) +
        "Les écritures, dépenses, règles de paie et fiches de tiers existantes suivent. " +
        "Aucun montant ne change. Les documents déjà exportés gardent leurs anciens numéros.",
      confirmLabel: "Renuméroter",
      tone: "warning",
    });
    if (!confirmed) return;
    try {
      await change.mutateAsync({
        account_digits: general,
        partner_account_digits: partner,
      });
      setPicked({});
      setNotice({ tone: "success", text: "Comptes renumérotés." });
    } catch (error) {
      const detail =
        error instanceof AxiosError ? error.response?.data?.detail : undefined;
      setNotice({
        tone: "danger",
        text: typeof detail === "string" ? detail : "Le changement a échoué.",
      });
    }
  };

  const options = ACCOUNT_DIGITS.map((digits) => (
    <option key={digits} value={digits}>
      {digits} chiffres
    </option>
  ));

  return (
    <Card className="space-y-4 p-5">
      <h2 className="text-title font-semibold text-ink">Numéros de compte</h2>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field
          label="Comptes du plan"
          hint={`Exemple, carburant : ${exampleAccount(general)}.`}
        >
          {({ id, describedBy }) => (
            <Select
              id={id}
              aria-describedby={describedBy}
              value={general}
              disabled={!canEdit || change.isPending}
              onChange={(event) =>
                setPicked({ ...picked, general: Number(event.target.value) })
              }
            >
              {options}
            </Select>
          )}
        </Field>
        <Field
          label="Comptes des clients et autres tiers"
          hint={`Exemple, client n° 1 : ${exampleCustomerAccount(partner)}. Jusqu'à ${customerCapacity(partner).toLocaleString("fr-FR")} clients au compte 4111.`}
        >
          {({ id, describedBy }) => (
            <Select
              id={id}
              aria-describedby={describedBy}
              value={partner}
              disabled={!canEdit || change.isPending}
              onChange={(event) =>
                setPicked({ ...picked, partner: Number(event.target.value) })
              }
            >
              {options}
            </Select>
          )}
        </Field>
      </div>
      {canEdit && (
        <Button onClick={apply} disabled={!dirty || change.isPending}>
          {change.isPending ? "Renumérotation…" : "Appliquer"}
        </Button>
      )}
      {notice && <Notice tone={notice.tone}>{notice.text}</Notice>}
    </Card>
  );
}
