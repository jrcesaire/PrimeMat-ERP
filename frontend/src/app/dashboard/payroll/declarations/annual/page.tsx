/**
 * Déclarations annuelles de paie — DISA, DASC, État 301, régularisation ITS.
 */
"use client";

import { useState } from "react";
import Link from "next/link";
import { Card } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/page-header";
import {
  useDascDeclaration,
  useDisaDeclaration,
  useItsRegularization,
  useState301Declaration,
} from "@/hooks/usePayroll";
import {
  downloadAnnualExcel,
  printDascReturn,
  printDisaReturn,
  printItsRegularization,
  printState301Return,
} from "@/lib/api/pdf";
import { formatCurrency } from "@/lib/utils";

const inputCls =
  "rounded-control border border-line px-3 py-2 text-body focus:border-line focus:outline-none";

type Tab = "disa" | "dasc" | "state301" | "its";

export default function AnnualDeclarationsPage() {
  const currentYear = new Date().getFullYear();
  const [year, setYear] = useState(currentYear);
  const [tab, setTab] = useState<Tab>("disa");
  const { data: disa } = useDisaDeclaration(year);
  const { data: dasc } = useDascDeclaration(year);
  const { data: state301 } = useState301Declaration(year);
  const { data: its } = useItsRegularization(year);

  const exportKey = {
    disa: "disa",
    dasc: "dasc",
    state301: "state-301",
    its: "its-regularization",
  } as const;

  const printCurrent = () => {
    if (tab === "disa") return printDisaReturn(year);
    if (tab === "dasc") return printDascReturn(year);
    if (tab === "state301") return printState301Return(year);
    return printItsRegularization(year);
  };

  const tabs: { key: Tab; label: string }[] = [
    { key: "disa", label: "DISA" },
    { key: "dasc", label: "DASC" },
    { key: "state301", label: "État 301" },
    { key: "its", label: "Régularisation ITS" },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Déclarations annuelles"
        subtitle="DISA, DASC, État 301 et régularisation annuelle de l'ITS."
      />

      <div className="flex flex-wrap items-end gap-3">
        <div>
          <label htmlFor="payroll-declarations-annual-1" className="mb-1 block text-small text-muted">Exercice</label>
          <input id="payroll-declarations-annual-1"
            className={inputCls}
            type="number"
            value={year}
            onChange={(e) => setYear(Number(e.target.value))}
          />
        </div>
        <Link
          href="/dashboard/payroll/declarations"
          className="text-body text-muted underline-offset-2 hover:text-ink hover:underline"
        >
          ← Déclarations mensuelles
        </Link>
      </div>

      <div className="flex flex-wrap gap-2">
        {tabs.map((item) => (
          <button
            key={item.key}
            type="button"
            onClick={() => setTab(item.key)}
            className={`rounded-control px-4 py-2 text-body transition ${
              tab === item.key
                ? "bg-ink text-white"
                : "border border-line bg-surface text-muted hover:text-ink"
            }`}
          >
            {item.label}
          </button>
        ))}
      </div>

      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={printCurrent}
          className="rounded-control border border-line px-4 py-2 text-body text-muted hover:text-ink"
        >
          Exporter en PDF
        </button>
        <button
          type="button"
          onClick={() => downloadAnnualExcel(exportKey[tab], year)}
          className="rounded-control border border-line px-4 py-2 text-body text-muted hover:text-ink"
        >
          Exporter en Excel
        </button>
      </div>

      {tab === "disa" && disa && (
        <Card className="p-0">
          <div className="border-b border-line px-5 py-3">
            <h3 className="font-semibold">DISA {disa.year}</h3>
            <p className="text-small text-muted">
              {disa.employee_count} salarié(s) — brut annuel{" "}
              {formatCurrency(disa.totals.gross_annual)}.
            </p>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-body">
              <thead className="bg-subtle text-left text-micro uppercase tracking-[0.06em] text-muted">
                <tr>
                  <th className="px-4 py-2">Salarié</th>
                  <th className="px-4 py-2">CNPS</th>
                  <th className="px-4 py-2 text-right">Mois</th>
                  <th className="px-4 py-2 text-right">Brut annuel</th>
                  <th className="px-4 py-2 text-right">Base retraite</th>
                  <th className="px-4 py-2 text-right">Base PF/AT/AM</th>
                </tr>
              </thead>
              <tbody>
                {disa.lines.map((line) => (
                  <tr key={line.employee_id} className="border-t border-line">
                    <td className="px-4 py-2">{line.employee}</td>
                    <td className="px-4 py-2">{line.cnps_number || "—"}</td>
                    <td className="px-4 py-2 text-right">{line.months_worked}</td>
                    <td className="px-4 py-2 text-right">{formatCurrency(line.gross_annual)}</td>
                    <td className="px-4 py-2 text-right">{formatCurrency(line.retirement_base)}</td>
                    <td className="px-4 py-2 text-right">{formatCurrency(line.other_branches_base)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {tab === "disa" && !disa && (
        <p className="text-body text-faint">Aucune donnée pour cet exercice.</p>
      )}

      {tab === "dasc" && dasc && (
        <Card className="p-5">
          <h3 className="mb-4 text-body font-semibold">DASC {dasc.year}</h3>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {[
              ["Total I — déclaré", dasc.total_i_declared],
              ["Total II — payé", dasc.total_ii_paid],
              ["Total III — dû", dasc.total_iii_due],
              ["Total IV — régularisation", dasc.total_iv_regularization],
              ["Total V — solde", dasc.total_v_balance],
              ["À payer", dasc.amount_due],
            ].map(([label, value]) => (
              <div key={String(label)} className="rounded-control bg-subtle p-3">
                <p className="text-small text-muted">{label}</p>
                <p className="text-body font-semibold">{formatCurrency(Number(value))}</p>
              </div>
            ))}
          </div>
          <p className="mt-3 text-small text-muted">{dasc.note}</p>
        </Card>
      )}

      {tab === "dasc" && !dasc && (
        <p className="text-body text-faint">Aucune donnée pour cet exercice.</p>
      )}
      {tab === "state301" && state301 && (
        <Card className="p-0">
          <div className="border-b border-line px-5 py-3">
            <h3 className="font-semibold">État 301 — {state301.year}</h3>
            <p className="text-small text-muted">
              Seuil {formatCurrency(state301.threshold)} — {state301.employee_count} salarié(s).
            </p>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-body">
              <thead className="bg-subtle text-left text-micro uppercase tracking-[0.06em] text-muted">
                <tr>
                  <th className="px-4 py-2">Salarié</th>
                  <th className="px-4 py-2">Emploi</th>
                  <th className="px-4 py-2">CNPS</th>
                  <th className="px-4 py-2 text-right">Enfants</th>
                  <th className="px-4 py-2 text-right">Brut avant retraite</th>
                  <th className="px-4 py-2 text-right">Brut après retraite</th>
                  <th className="px-4 py-2 text-right">ITS retenu</th>
                </tr>
              </thead>
              <tbody>
                {state301.lines.map((line) => (
                  <tr key={line.employee_id} className="border-t border-line">
                    <td className="px-4 py-2">{line.last_name} {line.first_name}</td>
                    <td className="px-4 py-2">{line.job_title || "—"}</td>
                    <td className="px-4 py-2">{line.cnps_number || "—"}</td>
                    <td className="px-4 py-2 text-right">{line.children}</td>
                    <td className="px-4 py-2 text-right">{formatCurrency(line.gross_before_retirement)}</td>
                    <td className="px-4 py-2 text-right">{formatCurrency(line.gross_after_retirement)}</td>
                    <td className="px-4 py-2 text-right font-semibold">{formatCurrency(line.its_withheld)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {state301.departed.length > 0 && (
            <div className="border-t border-line p-5">
              <h4 className="mb-2 text-body font-semibold">Salariés sortis</h4>
              <table className="w-full text-body">
                <thead className="text-left text-micro uppercase tracking-[0.06em] text-muted">
                  <tr>
                    <th className="py-2">Salarié</th>
                    <th className="py-2">Départ</th>
                    <th className="py-2 text-right">Salaire</th>
                    <th className="py-2 text-right">Indemnités</th>
                  </tr>
                </thead>
                <tbody>
                  {state301.departed.map((line) => (
                    <tr key={line.employee_id} className="border-t border-line">
                      <td className="py-2">{line.employee}</td>
                      <td className="py-2">{line.departure_date}</td>
                      <td className="py-2 text-right">{formatCurrency(line.salary)}</td>
                      <td className="py-2 text-right">{formatCurrency(line.termination_amount)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}

      {tab === "state301" && !state301 && (
        <p className="text-body text-faint">Aucune donnée pour cet exercice.</p>
      )}

      {tab === "its" && its && (
        <Card className="p-0">
          <div className="border-b border-line px-5 py-3">
            <h3 className="font-semibold">Régularisation ITS — {its.year}</h3>
            <p className="text-small text-muted">
              Retenu {formatCurrency(its.total_withheld)} — dû{" "}
              {formatCurrency(its.total_due)} — ajustement{" "}
              {formatCurrency(its.total_adjustment)}.
            </p>
          </div>
          <table className="w-full text-body">
            <thead className="bg-subtle text-left text-micro uppercase tracking-[0.06em] text-muted">
              <tr>
                <th className="px-4 py-2">Salarié</th>
                <th className="px-4 py-2 text-right">Parts</th>
                <th className="px-4 py-2 text-right">Mois</th>
                <th className="px-4 py-2 text-right">Brut annuel</th>
                <th className="px-4 py-2 text-right">Retenu</th>
                <th className="px-4 py-2 text-right">Dû</th>
                <th className="px-4 py-2 text-right">Ajustement</th>
              </tr>
            </thead>
            <tbody>
              {its.lines.map((line) => (
                <tr key={line.employee_id} className="border-t border-line">
                  <td className="px-4 py-2">{line.employee}</td>
                  <td className="px-4 py-2 text-right">{line.parts}</td>
                  <td className="px-4 py-2 text-right">{line.months}</td>
                  <td className="px-4 py-2 text-right">{formatCurrency(line.gross_annual)}</td>
                  <td className="px-4 py-2 text-right">{formatCurrency(line.its_withheld)}</td>
                  <td className="px-4 py-2 text-right">{formatCurrency(line.its_due)}</td>
                  <td className="px-4 py-2 text-right font-semibold">{formatCurrency(line.adjustment)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="border-t border-line px-4 py-2 text-small text-muted">
            Méthode : {its.method}. À valider avec la DGI avant production.
          </p>
        </Card>
      )}

      {tab === "its" && !its && (
        <p className="text-body text-faint">Aucune donnée pour cet exercice.</p>
      )}
    </div>
  );
}
