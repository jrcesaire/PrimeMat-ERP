/**
 * Déclarations CNPS & ITS par période de paie.
 */
"use client";

import { useState } from "react";
import Link from "next/link";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/ui/page-header";
import {
  useCmuDeclaration,
  useCnpsDeclaration,
  useDgiDeclaration,
  useDeclarationStatus,
  useDeclarationSnapshot,
  useFdfpDeclaration,
  useItsDeclaration,
  usePayrollPeriods,
  useUpdateDeclarationStatus,
} from "@/hooks/usePayroll";
import {
  downloadDeclarationExcel,
  printCmuReturn,
  printCnpsReturn,
  printDgiReturn,
  printFdfpReturn,
  printItsReturn,
} from "@/lib/api/pdf";
import { formatCurrency } from "@/lib/utils";

const inputCls =
  "rounded-control border border-line px-3 py-2 text-body focus:border-line focus:outline-none";

export default function DeclarationsPage() {
  const { data: periods = [] } = usePayrollPeriods();
  const [periodId, setPeriodId] = useState<number | null>(null);
  const [tab, setTab] = useState<"cnps" | "its" | "cmu" | "fdfp" | "dgi">("cnps");
  const { data: cnps } = useCnpsDeclaration(periodId);
  const { data: its } = useItsDeclaration(periodId);
  const { data: cmu } = useCmuDeclaration(periodId);
  const { data: fdfp } = useFdfpDeclaration(periodId);
  const { data: dgi } = useDgiDeclaration(periodId);
  const { data: status } = useDeclarationStatus(tab, periodId);
  const { data: snapshot } = useDeclarationSnapshot(tab, periodId);
  const updateStatus = useUpdateDeclarationStatus();

  const statusLabels = {
    draft: "Brouillon",
    generated: "Généré",
    filed: "Déposé",
    paid: "Payé",
  } as const;
  const nextStatus = {
    draft: "generated",
    generated: "filed",
    filed: "paid",
    paid: null,
  } as const;
  const next = status ? nextStatus[status.status] : null;

  const tabs: { key: typeof tab; label: string }[] = [
    { key: "cnps", label: "CNPS" },
    { key: "its", label: "ITS" },
    { key: "cmu", label: "CMU" },
    { key: "fdfp", label: "FDFP" },
    { key: "dgi", label: "DGI" },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Déclarations sociales et fiscales"
        subtitle="CNPS, ITS, CMU, FDFP et déclaration DGI, par période de paie."
      />

      <Card className="flex flex-wrap items-end gap-3 p-5">
        <div>
          <label htmlFor="payroll-declarations-1" className="mb-1 block text-small text-muted">Période de paie</label>
          <select id="payroll-declarations-1"
            className={inputCls}
            value={periodId ?? ""}
            onChange={(e) => setPeriodId(e.target.value ? Number(e.target.value) : null)}
          >
            <option value="">— Sélectionner —</option>
            {periods.map((p) => (
              <option key={p.id} value={p.id}>{p.name}</option>
            ))}
          </select>
        </div>
        <Button
          variant="outline"
          disabled={!periodId}
          onClick={() => periodId && printCnpsReturn(periodId)}
        >
          Bordereau CNPS (PDF)
        </Button>
        <Button
          variant="outline"
          disabled={!periodId}
          onClick={() => periodId && printItsReturn(periodId)}
        >
          État ITS (PDF)
        </Button>
        <Button
          variant="outline"
          disabled={!periodId}
          onClick={() => periodId && printCmuReturn(periodId)}
        >
          CMU (PDF)
        </Button>
        <Button
          variant="outline"
          disabled={!periodId}
          onClick={() => periodId && printFdfpReturn(periodId)}
        >
          FDFP (PDF)
        </Button>
        <Button
          variant="outline"
          disabled={!periodId}
          onClick={() => periodId && printDgiReturn(periodId)}
        >
          DGI (PDF)
        </Button>
        <Button
          disabled={!periodId}
          onClick={() => periodId && downloadDeclarationExcel(tab, periodId)}
        >
          Excel ({tab.toUpperCase()})
        </Button>
      </Card>

      {periodId && status && (
        <Card className="flex flex-wrap items-center justify-between gap-3 p-5">
          <div>
            <p className="text-small text-muted">Statut de la déclaration {tab.toUpperCase()}</p>
            <p className="text-body font-semibold">{statusLabels[status.status]}</p>
            {status.line_count > 0 && (
              <p className="text-small text-muted">
                {status.line_count} ligne(s) figée(s)
                {status.generated_at
                  ? ` le ${new Date(status.generated_at).toLocaleString("fr-FR")}`
                  : ""}
              </p>
            )}
            {status.reference && (
              <p className="text-small text-muted">Référence : {status.reference}</p>
            )}
          </div>
          {next && (
            <Button
              variant="outline"
              disabled={updateStatus.isPending}
              onClick={() =>
                updateStatus.mutate({
                  declarationType: tab,
                  periodId,
                  status: next,
                })
              }
            >
              Marquer « {statusLabels[next]} »
            </Button>
          )}
        </Card>
      )}

      {snapshot && snapshot.line_count > 0 && (
        <Card className="p-0">
          <details>
            <summary className="cursor-pointer px-5 py-3 text-body font-semibold">
              Détail figé — {snapshot.line_count} ligne(s)
            </summary>
            <div className="overflow-x-auto border-t border-line">
              <table className="w-full text-body">
                <thead className="bg-subtle text-left text-micro uppercase tracking-[0.06em] text-muted">
                  <tr>
                    <th className="px-4 py-2">Code</th>
                    <th className="px-4 py-2">Libellé</th>
                    <th className="px-4 py-2 text-right">Base</th>
                    <th className="px-4 py-2 text-right">Part salariale</th>
                    <th className="px-4 py-2 text-right">Part patronale</th>
                    <th className="px-4 py-2 text-right">Total</th>
                  </tr>
                </thead>
                <tbody>
                  {snapshot.lines.map((line) => (
                    <tr key={line.id} className="border-t border-line">
                      <td className="px-4 py-2">{line.code || "—"}</td>
                      <td className="px-4 py-2">{line.label || "—"}</td>
                      <td className="px-4 py-2 text-right">{formatCurrency(line.base)}</td>
                      <td className="px-4 py-2 text-right">
                        {formatCurrency(line.employee_amount)}
                      </td>
                      <td className="px-4 py-2 text-right">
                        {formatCurrency(line.employer_amount)}
                      </td>
                      <td className="px-4 py-2 text-right font-semibold">
                        {formatCurrency(line.amount)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </Card>
      )}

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

      <div className="flex flex-wrap items-center gap-3">
        <Link
          href="/dashboard/payroll/declarations/annual"
          className="rounded-control border border-line px-4 py-2 text-body text-muted hover:text-ink"
        >
          Déclarations annuelles (DISA, DASC, État 301)
        </Link>
      </div>

      {tab === "cnps" && cnps && (
        <Card className="p-0">
          <div className="border-b border-line px-5 py-3">
            <h3 className="font-semibold">Bordereau CNPS</h3>
            <p className="text-small text-muted">
              Base cotisable : {formatCurrency(cnps.base)} — effectif :{" "}
              {cnps.employee_count} salarié(s).
            </p>
          </div>
          <table className="w-full text-body">
            <thead className="bg-subtle text-left text-micro uppercase tracking-[0.06em] text-muted">
              <tr>
                <th className="px-4 py-2">Organisme</th>
                <th className="px-4 py-2 text-right">Part salariale</th>
                <th className="px-4 py-2 text-right">Part patronale</th>
                <th className="px-4 py-2 text-right">Total</th>
              </tr>
            </thead>
            <tbody>
              {cnps.registers.map((reg) => (
                <tr key={reg.code} className="border-t border-line">
                  <td className="px-4 py-2">{reg.name} <span className="text-faint">({reg.code})</span></td>
                  <td className="px-4 py-2 text-right">{formatCurrency(reg.employee)}</td>
                  <td className="px-4 py-2 text-right">{formatCurrency(reg.employer)}</td>
                  <td className="px-4 py-2 text-right font-semibold">{formatCurrency(reg.total)}</td>
                </tr>
              ))}
              <tr className="border-t border-line bg-ink text-white">
                <td className="px-4 py-2 font-semibold">TOTAL À VERSER</td>
                <td className="px-4 py-2 text-right">{formatCurrency(cnps.employee_total)}</td>
                <td className="px-4 py-2 text-right">{formatCurrency(cnps.employer_total)}</td>
                <td className="px-4 py-2 text-right font-bold">{formatCurrency(cnps.grand_total)}</td>
              </tr>
            </tbody>
          </table>
        </Card>
      )}

      {tab === "its" && its && (
        <Card className="p-0">
          <div className="border-b border-line px-5 py-3">
            <h3 className="font-semibold">État ITS</h3>
            <p className="text-small text-muted">
              Total retenu : {formatCurrency(its.total_its)} sur {its.employee_count} salarié(s).
            </p>
          </div>
          <table className="w-full text-body">
            <thead className="bg-subtle text-left text-micro uppercase tracking-[0.06em] text-muted">
              <tr>
                <th className="px-4 py-2">Salarié</th>
                <th className="px-4 py-2 text-right">Parts</th>
                <th className="px-4 py-2 text-right">Brut imposable</th>
                <th className="px-4 py-2 text-right">ITS net</th>
              </tr>
            </thead>
            <tbody>
              {its.lines.map((line) => (
                <tr key={line.employee_id} className="border-t border-line">
                  <td className="px-4 py-2">{line.employee}</td>
                  <td className="px-4 py-2 text-right">{line.parts}</td>
                  <td className="px-4 py-2 text-right">{formatCurrency(line.gross)}</td>
                  <td className="px-4 py-2 text-right font-semibold">{formatCurrency(line.its)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}

      {tab === "cmu" && cmu && (
        <Card className="p-0">
          <div className="border-b border-line px-5 py-3">
            <h3 className="font-semibold">Déclaration CMU</h3>
            <p className="text-small text-muted">
              {cmu.covered_persons} personne(s) couverte(s) — total{" "}
              {formatCurrency(cmu.grand_total)}.
            </p>
          </div>
          <table className="w-full text-body">
            <thead className="bg-subtle text-left text-micro uppercase tracking-[0.06em] text-muted">
              <tr>
                <th className="px-4 py-2">Salarié</th>
                <th className="px-4 py-2 text-right">Personnes</th>
                <th className="px-4 py-2 text-right">Part salariale</th>
                <th className="px-4 py-2 text-right">Part employeur</th>
                <th className="px-4 py-2 text-right">Total</th>
              </tr>
            </thead>
            <tbody>
              {cmu.lines.map((line) => (
                <tr key={line.employee_id} className="border-t border-line">
                  <td className="px-4 py-2">{line.employee}</td>
                  <td className="px-4 py-2 text-right">{line.covered_persons}</td>
                  <td className="px-4 py-2 text-right">{formatCurrency(line.employee_share)}</td>
                  <td className="px-4 py-2 text-right">{formatCurrency(line.employer_share)}</td>
                  <td className="px-4 py-2 text-right font-semibold">{formatCurrency(line.total)}</td>
                </tr>
              ))}
              <tr className="border-t border-line bg-ink text-white">
                <td className="px-4 py-2 font-semibold">TOTAL</td>
                <td className="px-4 py-2 text-right">{cmu.covered_persons}</td>
                <td className="px-4 py-2 text-right">{formatCurrency(cmu.employee_total)}</td>
                <td className="px-4 py-2 text-right">{formatCurrency(cmu.employer_total)}</td>
                <td className="px-4 py-2 text-right font-bold">{formatCurrency(cmu.grand_total)}</td>
              </tr>
            </tbody>
          </table>
        </Card>
      )}

      {tab === "fdfp" && fdfp && (
        <Card className="p-0">
          <div className="border-b border-line px-5 py-3">
            <h3 className="font-semibold">Déclaration FDFP</h3>
            <p className="text-small text-muted">
              Base {formatCurrency(fdfp.base)} — total {formatCurrency(fdfp.grand_total)}.
            </p>
          </div>
          <table className="w-full text-body">
            <thead className="bg-subtle text-left text-micro uppercase tracking-[0.06em] text-muted">
              <tr>
                <th className="px-4 py-2">Salarié</th>
                <th className="px-4 py-2 text-right">Base</th>
                <th className="px-4 py-2 text-right">Apprentissage 0,4 %</th>
                <th className="px-4 py-2 text-right">Formation 1,2 %</th>
                <th className="px-4 py-2 text-right">Total</th>
              </tr>
            </thead>
            <tbody>
              {fdfp.lines.map((line) => (
                <tr key={line.employee_id} className="border-t border-line">
                  <td className="px-4 py-2">{line.employee}</td>
                  <td className="px-4 py-2 text-right">{formatCurrency(line.base)}</td>
                  <td className="px-4 py-2 text-right">{formatCurrency(line.apprenticeship)}</td>
                  <td className="px-4 py-2 text-right">{formatCurrency(line.training)}</td>
                  <td className="px-4 py-2 text-right font-semibold">{formatCurrency(line.total)}</td>
                </tr>
              ))}
              <tr className="border-t border-line bg-ink text-white">
                <td className="px-4 py-2 font-semibold">TOTAL</td>
                <td className="px-4 py-2 text-right">{formatCurrency(fdfp.base)}</td>
                <td className="px-4 py-2 text-right">{formatCurrency(fdfp.apprenticeship_total)}</td>
                <td className="px-4 py-2 text-right">{formatCurrency(fdfp.training_total)}</td>
                <td className="px-4 py-2 text-right font-bold">{formatCurrency(fdfp.grand_total)}</td>
              </tr>
            </tbody>
          </table>
        </Card>
      )}

      {tab === "dgi" && dgi && (
        <Card className="p-0">
          <div className="border-b border-line px-5 py-3">
            <h3 className="font-semibold">Déclaration DGI mensuelle</h3>
            <p className="text-small text-muted">
              Base {formatCurrency(dgi.base)} — total {formatCurrency(dgi.grand_total)}.
            </p>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-body">
              <thead className="bg-subtle text-left text-micro uppercase tracking-[0.06em] text-muted">
                <tr>
                  <th className="px-4 py-2">Salarié</th>
                  <th className="px-4 py-2 text-right">Base</th>
                  <th className="px-4 py-2 text-right">ITS</th>
                  <th className="px-4 py-2 text-right">CN</th>
                  <th className="px-4 py-2 text-right">TAP</th>
                  <th className="px-4 py-2 text-right">TFP</th>
                  <th className="px-4 py-2 text-right">CE expat.</th>
                  <th className="px-4 py-2 text-right">Total</th>
                </tr>
              </thead>
              <tbody>
                {dgi.lines.map((line) => (
                  <tr key={line.employee_id} className="border-t border-line">
                    <td className="px-4 py-2">{line.employee}</td>
                    <td className="px-4 py-2 text-right">{formatCurrency(line.base)}</td>
                    <td className="px-4 py-2 text-right">{formatCurrency(line.its)}</td>
                    <td className="px-4 py-2 text-right">{formatCurrency(line.contribution_nationale)}</td>
                    <td className="px-4 py-2 text-right">{formatCurrency(line.apprenticeship)}</td>
                    <td className="px-4 py-2 text-right">{formatCurrency(line.training)}</td>
                    <td className="px-4 py-2 text-right">{formatCurrency(line.ce_expatriate)}</td>
                    <td className="px-4 py-2 text-right font-semibold">{formatCurrency(line.total)}</td>
                  </tr>
                ))}
                <tr className="border-t border-line bg-ink text-white">
                  <td className="px-4 py-2 font-semibold">TOTAL</td>
                  <td className="px-4 py-2 text-right">{formatCurrency(dgi.base)}</td>
                  <td className="px-4 py-2 text-right">{formatCurrency(dgi.its)}</td>
                  <td className="px-4 py-2 text-right">{formatCurrency(dgi.contribution_nationale)}</td>
                  <td className="px-4 py-2 text-right">{formatCurrency(dgi.apprenticeship)}</td>
                  <td className="px-4 py-2 text-right">{formatCurrency(dgi.training)}</td>
                  <td className="px-4 py-2 text-right">{formatCurrency(dgi.ce_expatriate)}</td>
                  <td className="px-4 py-2 text-right font-bold">{formatCurrency(dgi.grand_total)}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {!periodId && (
        <p className="text-body text-faint">
          Sélectionnez une période pour afficher les déclarations.
        </p>
      )}
    </div>
  );
}
