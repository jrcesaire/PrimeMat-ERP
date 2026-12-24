/**
 * Paramètres de paie — taux et barèmes par défaut (configurables).
 *
 * Ces valeurs alimentent le moteur de calcul (SMIG, taux CNPS, plafond, RICF,
 * exonération transport) et le barème ITS appliqué à la structure de paie.
 */
"use client";

import { useEffect, useState } from "react";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/ui/page-header";
import {
  useApplyPayrollSettings,
  usePayrollSettings,
  useUpdatePayrollSettings,
} from "@/hooks/usePayroll";
import type { PayrollItsBracket, PayrollSettings } from "@/lib/types";

const inputCls =
  "w-full rounded-control border border-line px-3 py-2 text-body focus:border-line focus:outline-none";

type Field = {
  key: keyof PayrollSettings;
  label: string;
  step?: string;
  hint?: string;
};

const SECTIONS: { title: string; description: string; fields: Field[] }[] = [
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
      { key: "cnps_ret_sal_rate", label: "Retraite — salarié (%)", step: "0.01" },
      { key: "cnps_ret_pat_rate", label: "Retraite — employeur (%)", step: "0.01" },
      { key: "cnps_pf_rate", label: "Prestations familiales (%)", step: "0.01" },
      { key: "cnps_maternity_rate", label: "Maternité (%)", step: "0.01" },
      { key: "cnps_at_rate", label: "AT/MP (%)", step: "0.01" },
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
    fields: [
      { key: "ricf_per_half_part", label: "RICF par demi-part (FCFA)" },
    ],
  },
  {
    title: "Taxes employeur",
    description: "Contribution nationale et taxes FDFP, à la charge de l'employeur.",
    fields: [
      { key: "contribution_nationale_rate", label: "Contribution nationale (%)", step: "0.01" },
      { key: "apprenticeship_tax_rate", label: "Taxe d'apprentissage (%)", step: "0.01" },
      { key: "training_tax_rate", label: "Formation continue (%)", step: "0.01" },
      { key: "employer_contribution_expat_rate", label: "CE expatrié (%)", step: "0.01" },
    ],
  },
];

export default function PayrollSettingsPage() {
  const { data: settings, isLoading } = usePayrollSettings();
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
      setError(
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
          "Échec de l'enregistrement.",
      );
    }
  };

  const applyNow = async () => {
    setError(null);
    setNotice(null);
    try {
      await apply.mutateAsync();
      setNotice("Structure de paie mise à jour avec les paramètres actifs.");
    } catch (err) {
      setError(
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
          "Échec de l'application.",
      );
    }
  };

  const updateBracket = (
    index: number,
    patch: Partial<PayrollItsBracket>,
  ) => {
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
            <p className="text-body font-semibold">
              Version active {settings._meta.version ? `v${settings._meta.version}` : ""}
            </p>
            <p className="text-small text-muted">
              {settings._meta.name || settings._meta.code} — effet du{" "}
              {settings._meta.effective_from || "—"}
            </p>
          </div>
          <span className="rounded-full bg-success-soft px-3 py-1 text-small text-success">
            {settings._meta.status || "active"}
          </span>
        </Card>
      )}
      {error && (
        <div className="rounded-control bg-danger-soft px-4 py-2 text-body text-danger">{error}</div>
      )}
      {notice && (
        <div className="rounded-control bg-success-soft px-4 py-2 text-body text-success">
          {notice}
        </div>
      )}

      {isLoading ? (
        <div className="text-body text-muted">Chargement…</div>
      ) : (
        <>
          {SECTIONS.map((section) => (
            <Card key={section.title} className="p-5">
              <h3 className="text-body font-semibold">{section.title}</h3>
              <p className="mb-4 text-small text-muted">{section.description}</p>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {section.fields.map((field) => (
                  <div key={String(field.key)}>
                    <label className="mb-1 block text-small text-muted">
                      {field.label}
                    </label>
                    <input aria-label={field.label}
                      className={inputCls}
                      type="number"
                      step={field.step}
                      value={form[String(field.key)] ?? 0}
                      onChange={(e) =>
                        setForm({ ...form, [String(field.key)]: Number(e.target.value) })
                      }
                    />
                  </div>
                ))}
              </div>
            </Card>
          ))}

          <Card className="p-5">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-body font-semibold">Barème ITS</h3>
                <p className="text-small text-muted">
                  Tranches mensuelles. La dernière ligne doit laisser « Jusqu'à » vide.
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
            <div className="space-y-2">
              {brackets.map((bracket, index) => (
                <div key={index} className="flex flex-wrap items-end gap-2">
                  <div className="min-w-[180px] flex-1">
                    <label className="mb-1 block text-small text-muted">
                      Jusqu'à (FCFA, vide = au-delà)
                    </label>
                    <input aria-label="Jusqu'à (FCFA, vide = au-delà)"
                      className={inputCls}
                      type="number"
                      value={bracket.up_to ?? ""}
                      onChange={(e) =>
                        updateBracket(index, {
                          up_to: e.target.value === "" ? null : Number(e.target.value),
                        })
                      }
                    />
                  </div>
                  <div className="w-[140px]">
                    <label className="mb-1 block text-small text-muted">Taux (%)</label>
                    <input aria-label="Taux (%)"
                      className={inputCls}
                      type="number"
                      step="0.01"
                      value={bracket.rate}
                      onChange={(e) =>
                        updateBracket(index, { rate: Number(e.target.value) })
                      }
                    />
                  </div>
                  <Button
                    variant="outline"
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

          <div className="flex flex-wrap gap-3">
            <Button onClick={save} disabled={update.isPending}>
              Enregistrer une nouvelle version
            </Button>
            <Button variant="outline" onClick={applyNow} disabled={apply.isPending}>
              Appliquer à la structure
            </Button>
          </div>
        </>
      )}
    </div>
  );
}
