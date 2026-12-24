/**
 * Paramètres de paie — taux et barèmes par défaut (configurables).
 *
 * Ces valeurs alimentent le moteur de calcul (SMIG, taux CNPS, plafond, RICF,
 * exonération transport) et le barème ITS appliqué à la structure de paie.
 */
"use client";

import { useEffect, useState } from "react";
import { Notice } from "@/components/ui/notice";
import { StatePill } from "@/components/payroll/state-pill";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { NumberInput } from "@/components/ui/number-input";
import { PageHeader } from "@/components/ui/page-header";
import { BlockSkeleton } from "@/components/ui/skeleton";
import {
  useApplyPayrollSettings,
  usePayrollSettings,
  useUpdatePayrollSettings,
} from "@/hooks/usePayroll";
import { handleApiError } from "@/lib/api/client";
import { PARAMETER_STATES } from "@/lib/payroll";
import type { PayrollItsBracket, PayrollSettings } from "@/lib/types";
import { formatDate } from "@/lib/utils";

type SettingField = {
  key: keyof PayrollSettings;
  label: string;
};

const SECTIONS: { title: string; description: string; fields: SettingField[] }[] = [
  {
    title: "Général",
    description: "SMIG, transport et plafond de parts fiscales.",
    fields: [
      { key: "smig", label: "SMIG mensuel (FCFA)" },
      { key: "transport_exempt", label: "Exonération transport (FCFA)" },
      { key: "max_tax_parts", label: "Nombre maximum de parts" },
    ],
  },
  {
    title: "CNPS",
    description: "Taux et plafonds par branche. Les plafonds sont distincts.",
    fields: [
      { key: "cnps_ret_sal_rate", label: "Retraite — salarié (%)" },
      { key: "cnps_ret_pat_rate", label: "Retraite — employeur (%)" },
      { key: "cnps_pf_rate", label: "Prestations familiales (%)" },
      { key: "cnps_maternity_rate", label: "Maternité (%)" },
      { key: "cnps_at_rate", label: "AT/MP (%)" },
      { key: "cnps_retirement_ceiling", label: "Plafond retraite (FCFA)" },
      { key: "cnps_other_ceiling", label: "Plafond PF/AM/AT (FCFA)" },
      { key: "cnps_floor", label: "Plancher CNPS (FCFA)" },
    ],
  },
  {
    title: "CMU",
    description: "Forfait par personne couverte, partagé entre employeur et salarié.",
    fields: [
      { key: "cmu_rate_per_person", label: "Cotisation par personne (FCFA)" },
      { key: "cmu_employer_share", label: "Part employeur (FCFA)" },
      { key: "cmu_employee_share", label: "Part salarié (FCFA)" },
      { key: "cmu_max_children", label: "Enfants couverts par l'employeur" },
    ],
  },
  {
    title: "ITS",
    description: "Réduction pour charges de famille et barème progressif.",
    fields: [{ key: "ricf_per_half_part", label: "RICF par demi-part (FCFA)" }],
  },
  {
    title: "Taxes employeur",
    description: "Contribution nationale et taxes FDFP, à la charge de l'employeur.",
    fields: [
      { key: "contribution_nationale_rate", label: "Contribution nationale (%)" },
      { key: "apprenticeship_tax_rate", label: "Taxe d'apprentissage (%)" },
      { key: "training_tax_rate", label: "Formation continue (%)" },
      { key: "employer_contribution_expat_rate", label: "CE expatrié (%)" },
    ],
  },
];

export default function PayrollSettingsPage() {
  const { data: settings, isLoading, error: loadError } = usePayrollSettings();
  const update = useUpdatePayrollSettings();
  const apply = useApplyPayrollSettings();

  const [form, setForm] = useState<Record<string, number>>({});
  const [brackets, setBrackets] = useState<PayrollItsBracket[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    if (!settings) return;
    const next: Record<string, number> = {};
    for (const section of SECTIONS) {
      for (const field of section.fields) {
        const value = settings[field.key];
        if (typeof value === "number") next[String(field.key)] = value;
      }
    }
    setForm(next);
    setBrackets(settings.its_brackets ?? []);
  }, [settings]);

  const save = async () => {
    setError(null);
    setNotice(null);
    try {
      await update.mutateAsync({
        ...form,
        its_brackets: brackets,
      } as Partial<PayrollSettings>);
      setNotice(
        "Nouvelle version enregistrée. Elle devient active à la date d'effet. Cliquez sur « Appliquer » pour mettre à jour la structure.",
      );
    } catch (err) {
      setError(handleApiError(err).message);
    }
  };

  const applyNow = async () => {
    setError(null);
    setNotice(null);
    try {
      await apply.mutateAsync();
      setNotice("Structure de paie mise à jour avec les paramètres actifs.");
    } catch (err) {
      setError(handleApiError(err).message);
    }
  };

  const updateBracket = (index: number, patch: Partial<PayrollItsBracket>) => {
    setBrackets((current) =>
      current.map((bracket, i) => (i === index ? { ...bracket, ...patch } : bracket)),
    );
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Paramètres de paie"
        subtitle="Taux, plafonds, CMU et taxes FDFP. Les valeurs sont versionnées en base ; aucun taux n'est codé dans l'application."
      />
      {settings?._meta && (
        <Card className="flex flex-wrap items-center justify-between gap-3 p-4">
          <div>
            <p className="text-body font-semibold text-ink">
              Version active{" "}
              {settings._meta.version ? `v${settings._meta.version}` : ""}
            </p>
            <p className="text-small text-muted">
              {settings._meta.name || settings._meta.code} — effet du{" "}
              {formatDate(settings._meta.effective_from)}
            </p>
          </div>
          <StatePill
            states={PARAMETER_STATES}
            state={settings._meta.status || "active"}
          />
        </Card>
      )}
      {isLoading ? (
        <BlockSkeleton className="h-64" />
      ) : loadError ? (
        <Notice tone="danger">{handleApiError(loadError).message}</Notice>
      ) : (
        <>
          {SECTIONS.map((section) => (
            <Card key={section.title} className="p-5">
              <h2 className="text-body font-semibold text-ink">{section.title}</h2>
              <p className="mb-4 text-small text-muted">{section.description}</p>
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {section.fields.map((field) => (
                  <Field key={String(field.key)} label={field.label}>
                    {({ id }) => (
                      <NumberInput
                        id={id}
                        value={form[String(field.key)] ?? 0}
                        onChange={(value) =>
                          setForm((current) => ({
                            ...current,
                            [String(field.key)]: value,
                          }))
                        }
                      />
                    )}
                  </Field>
                ))}
              </div>
            </Card>
          ))}

          <Card className="p-5">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-body font-semibold text-ink">Barème ITS</h2>
                <p className="text-small text-muted">
                  Tranches mensuelles. Laissez le plafond de la dernière tranche vide :
                  elle couvre tout ce qui dépasse.
                </p>
              </div>
              <Button
                variant="outline"
                onClick={() =>
                  setBrackets((current) => [...current, { up_to: null, rate: 0 }])
                }
              >
                Ajouter une tranche
              </Button>
            </div>
            <div className="space-y-3">
              {brackets.map((bracket, index) => (
                <div key={index} className="flex flex-wrap items-end gap-2">
                  <Field
                    label={`Tranche ${index + 1} — jusqu'à (FCFA)`}
                    className="min-w-[180px] flex-1"
                  >
                    {({ id }) => (
                      <NumberInput
                        id={id}
                        placeholder="au-delà"
                        value={bracket.up_to}
                        onChange={(value, raw) =>
                          updateBracket(index, { up_to: raw === "" ? null : value })
                        }
                      />
                    )}
                  </Field>
                  <Field label={`Taux ${index + 1} (%)`} className="w-[140px]">
                    {({ id }) => (
                      <NumberInput
                        id={id}
                        value={bracket.rate}
                        onChange={(rate) => updateBracket(index, { rate })}
                      />
                    )}
                  </Field>
                  <Button
                    variant="outline"
                    aria-label={`Supprimer la tranche ${index + 1}`}
                    onClick={() =>
                      setBrackets((current) => current.filter((_, i) => i !== index))
                    }
                    disabled={brackets.length <= 1}
                  >
                    Supprimer
                  </Button>
                </div>
              ))}
            </div>
          </Card>

          {/* Le résultat s'affiche près des boutons, en bas d'une page longue. */}
          {error && <Notice tone="danger">{error}</Notice>}
          {notice && <Notice tone="success">{notice}</Notice>}
          <div className="flex flex-wrap gap-3">
            <Button onClick={save} loading={update.isPending}>
              Enregistrer une nouvelle version
            </Button>
            <Button variant="outline" onClick={applyNow} loading={apply.isPending}>
              Appliquer à la structure
            </Button>
          </div>
        </>
      )}
    </div>
  );
}
