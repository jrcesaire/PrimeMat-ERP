/**
 * Déclarations sociales et fiscales (CNPS, ITS, CMU, FDFP, DGI) par période.
 *
 * On choisit la période puis la déclaration : l'export, le statut et le tableau
 * portent tous sur l'onglet affiché.
 */
"use client";

import { useState } from "react";
import Link from "next/link";

import { AmountTable, DeclarationHeading } from "@/components/payroll/amount-table";
import { Notice } from "@/components/ui/notice";
import { PeriodCalendar, type CalendarMonth } from "@/components/payroll/period-calendar";
import { PeriodFormDialog } from "@/components/payroll/period-form-dialog";
import { StatePill } from "@/components/payroll/state-pill";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useConfirm } from "@/components/ui/confirm";
import { TableShell } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { PageHeader } from "@/components/ui/page-header";
import { RowsSkeleton } from "@/components/ui/skeleton";
import { Tabs } from "@/components/ui/tabs";
import {
  useCmuDeclaration,
  useCnpsDeclaration,
  useDeclarationSnapshot,
  useDeclarationStatus,
  useDgiDeclaration,
  useFdfpDeclaration,
  useItsDeclaration,
  usePayrollPeriods,
  useUpdateDeclarationStatus,
} from "@/hooks/usePayroll";
import { handleApiError } from "@/lib/api/client";
import {
  downloadDeclarationExcel,
  printCmuReturn,
  printCnpsReturn,
  printDgiReturn,
  printFdfpReturn,
  printItsReturn,
} from "@/lib/api/pdf";
import { DECLARATION_STATES, monthLabel } from "@/lib/payroll";
import { formatCurrency, formatNumber } from "@/lib/utils";

type Tab = "cnps" | "its" | "cmu" | "fdfp" | "dgi";

const TABS: { key: Tab; label: string }[] = [
  { key: "cnps", label: "CNPS" },
  { key: "its", label: "ITS" },
  { key: "cmu", label: "CMU" },
  { key: "fdfp", label: "FDFP" },
  { key: "dgi", label: "DGI" },
];

const PRINT: Record<Tab, (periodId: number) => Promise<unknown>> = {
  cnps: printCnpsReturn,
  its: printItsReturn,
  cmu: printCmuReturn,
  fdfp: printFdfpReturn,
  dgi: printDgiReturn,
};

/** Étape suivante d'une déclaration et action correspondante. */
const NEXT_STEP = {
  draft: { status: "generated", label: "Figer la déclaration" },
  generated: { status: "filed", label: "Marquer comme déposée" },
  filed: { status: "paid", label: "Marquer comme payée" },
  paid: null,
} as const;

export default function DeclarationsPage() {
  const { data: periods = [] } = usePayrollPeriods();
  const [periodId, setPeriodId] = useState<number | null>(null);
  // Mois choisi dans le calendrier ; il peut ne pas encore avoir de période.
  const [month, setMonth] = useState<CalendarMonth | null>(null);
  const [adding, setAdding] = useState(false);
  const [tab, setTab] = useState<Tab>("cnps");
  const [error, setError] = useState<string | null>(null);

  const cnpsQuery = useCnpsDeclaration(periodId);
  const itsQuery = useItsDeclaration(periodId);
  const cmuQuery = useCmuDeclaration(periodId);
  const fdfpQuery = useFdfpDeclaration(periodId);
  const dgiQuery = useDgiDeclaration(periodId);
  const cnps = cnpsQuery.data;
  const its = itsQuery.data;
  const cmu = cmuQuery.data;
  const fdfp = fdfpQuery.data;
  const dgi = dgiQuery.data;
  const current = {
    cnps: cnpsQuery,
    its: itsQuery,
    cmu: cmuQuery,
    fdfp: fdfpQuery,
    dgi: dgiQuery,
  }[tab];

  const { data: status } = useDeclarationStatus(tab, periodId);
  const { data: snapshot } = useDeclarationSnapshot(tab, periodId);
  const updateStatus = useUpdateDeclarationStatus();
  const confirm = useConfirm();

  const tabLabel = tab.toUpperCase();
  const next = status ? NEXT_STEP[status.status] : null;

  const run = async (fn: () => Promise<unknown>) => {
    setError(null);
    try {
      await fn();
    } catch (err) {
      setError(handleApiError(err).message);
    }
  };

  const advance = async () => {
    if (!next || !periodId) return;
    const { confirmed } = await confirm({
      title: `${next.label} (${tabLabel}) ?`,
      description:
        next.status === "generated"
          ? "Les montants affichés sont enregistrés tels quels comme détail de la déclaration."
          : "Le nouveau statut est enregistré avec la date du jour. Il n'y a pas de retour en arrière depuis cet écran.",
      confirmLabel: next.label,
      cancelLabel: "Annuler",
      tone: "warning",
    });
    if (!confirmed) return;
    await run(() =>
      updateStatus.mutateAsync({
        declarationType: tab,
        periodId,
        status: next.status,
      }),
    );
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Déclarations sociales et fiscales"
        subtitle="CNPS, ITS, CMU, FDFP et déclaration DGI, par période de paie."
        actions={
          <Link
            href="/dashboard/payroll/declarations/annual"
            className={buttonVariants({ variant: "outline" })}
          >
            Déclarations annuelles
          </Link>
        }
      />
      {error && <Notice tone="danger">{error}</Notice>}
      <PeriodFormDialog
        open={adding}
        onOpenChange={setAdding}
        month={month}
        onCreated={(period) => {
          const [year, no] = period.date_end.split("-").map(Number);
          setMonth({ year, month: no - 1 });
          setPeriodId(period.id);
        }}
      />

      <Card className="flex flex-wrap items-end justify-between gap-4 p-5">
        <div className="w-full space-y-1.5 sm:w-80">
          <p id="declaration-period" className="text-body font-medium text-ink">
            Période de paie
          </p>
          <PeriodCalendar
            labelledBy="declaration-period"
            periods={periods}
            value={month}
            periodId={periodId}
            onSelect={(next, period) => {
              setError(null);
              setMonth(next);
              setPeriodId(period?.id ?? null);
            }}
          />
        </div>
        {periodId && (
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" onClick={() => run(() => PRINT[tab](periodId))}>
              Exporter {tabLabel} en PDF
            </Button>
            <Button
              variant="outline"
              onClick={() => run(async () => downloadDeclarationExcel(tab, periodId))}
            >
              Exporter {tabLabel} en Excel
            </Button>
          </div>
        )}
      </Card>

      {!periodId ? (
        <TableShell>
          {month ? (
            <EmptyState
              title={`Aucune période de paie en ${monthLabel(month.year, month.month)}`}
              description="Créez la période, puis générez et validez son lot de bulletins : ses déclarations s'afficheront ici."
              action={<Button onClick={() => setAdding(true)}>Créer la période</Button>}
            />
          ) : (
            <EmptyState
              title="Aucune période sélectionnée"
              description="Choisissez un mois dans le calendrier pour afficher ses déclarations."
            />
          )}
        </TableShell>
      ) : (
        <>
          <Tabs
            value={tab}
            onChange={(value) => {
              setError(null);
              setTab(value);
            }}
            items={TABS}
          />

          {status && (
            <Card className="flex flex-wrap items-center justify-between gap-3 p-5">
              <div className="space-y-1">
                <p className="flex flex-wrap items-center gap-2 text-body font-semibold text-ink">
                  Déclaration {tabLabel}
                  <StatePill states={DECLARATION_STATES} state={status.status} />
                </p>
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
                  loading={updateStatus.isPending}
                  onClick={() => void advance()}
                >
                  {next.label}
                </Button>
              )}
            </Card>
          )}

          <TableShell>
            {current.isLoading && <RowsSkeleton />}
            {current.error && (
              <Notice tone="danger" className="m-4">
                {handleApiError(current.error).message}
              </Notice>
            )}

            {tab === "cnps" && cnps && (
              <>
                <DeclarationHeading title="Bordereau CNPS">
                  Base cotisable : {formatCurrency(cnps.base)} — effectif :{" "}
                  {cnps.employee_count} salarié(s).
                </DeclarationHeading>
                <AmountTable
                  label="Bordereau CNPS"
                  rows={cnps.registers}
                  rowKey={(reg) => reg.code}
                  columns={[
                    {
                      header: "Organisme",
                      text: true,
                      render: (reg) => (
                        <>
                          {reg.name} <span className="text-muted">({reg.code})</span>
                        </>
                      ),
                      total: "Total à verser",
                    },
                    {
                      header: "Part salariale",
                      render: (reg) => formatCurrency(reg.employee),
                      total: formatCurrency(cnps.employee_total),
                    },
                    {
                      header: "Part patronale",
                      render: (reg) => formatCurrency(reg.employer),
                      total: formatCurrency(cnps.employer_total),
                    },
                    {
                      header: "Total",
                      strong: true,
                      render: (reg) => formatCurrency(reg.total),
                      total: formatCurrency(cnps.grand_total),
                    },
                  ]}
                />
              </>
            )}

            {tab === "its" && its && (
              <>
                <DeclarationHeading title="État ITS">
                  Total retenu : {formatCurrency(its.total_its)} sur{" "}
                  {its.employee_count} salarié(s).
                </DeclarationHeading>
                <AmountTable
                  label="État ITS"
                  rows={its.lines}
                  rowKey={(line) => line.employee_id}
                  columns={[
                    {
                      header: "Salarié",
                      text: true,
                      render: (line) => line.employee,
                      total: "Total",
                    },
                    { header: "Parts", render: (line) => formatNumber(line.parts, 1) },
                    {
                      header: "Brut imposable",
                      render: (line) => formatCurrency(line.gross),
                    },
                    {
                      header: "ITS net",
                      strong: true,
                      render: (line) => formatCurrency(line.its),
                      total: formatCurrency(its.total_its),
                    },
                  ]}
                />
              </>
            )}

            {tab === "cmu" && cmu && (
              <>
                <DeclarationHeading title="Déclaration CMU">
                  {cmu.covered_persons} personne(s) couverte(s) — total{" "}
                  {formatCurrency(cmu.grand_total)}.
                </DeclarationHeading>
                <AmountTable
                  label="Déclaration CMU"
                  rows={cmu.lines}
                  rowKey={(line) => line.employee_id}
                  columns={[
                    {
                      header: "Salarié",
                      text: true,
                      render: (line) => line.employee,
                      total: "Total",
                    },
                    {
                      header: "Personnes",
                      render: (line) => line.covered_persons,
                      total: cmu.covered_persons,
                    },
                    {
                      header: "Part salariale",
                      render: (line) => formatCurrency(line.employee_share),
                      total: formatCurrency(cmu.employee_total),
                    },
                    {
                      header: "Part patronale",
                      render: (line) => formatCurrency(line.employer_share),
                      total: formatCurrency(cmu.employer_total),
                    },
                    {
                      header: "Total",
                      strong: true,
                      render: (line) => formatCurrency(line.total),
                      total: formatCurrency(cmu.grand_total),
                    },
                  ]}
                />
              </>
            )}

            {tab === "fdfp" && fdfp && (
              <>
                <DeclarationHeading title="Déclaration FDFP">
                  Base {formatCurrency(fdfp.base)} — total{" "}
                  {formatCurrency(fdfp.grand_total)}.
                </DeclarationHeading>
                <AmountTable
                  label="Déclaration FDFP"
                  rows={fdfp.lines}
                  rowKey={(line) => line.employee_id}
                  columns={[
                    {
                      header: "Salarié",
                      text: true,
                      render: (line) => line.employee,
                      total: "Total",
                    },
                    {
                      header: "Base",
                      render: (line) => formatCurrency(line.base),
                      total: formatCurrency(fdfp.base),
                    },
                    {
                      header: "Taxe d'apprentissage",
                      render: (line) => formatCurrency(line.apprenticeship),
                      total: formatCurrency(fdfp.apprenticeship_total),
                    },
                    {
                      header: "Formation continue",
                      render: (line) => formatCurrency(line.training),
                      total: formatCurrency(fdfp.training_total),
                    },
                    {
                      header: "Total",
                      strong: true,
                      render: (line) => formatCurrency(line.total),
                      total: formatCurrency(fdfp.grand_total),
                    },
                  ]}
                />
              </>
            )}

            {tab === "dgi" && dgi && (
              <>
                <DeclarationHeading title="Déclaration DGI mensuelle">
                  Base {formatCurrency(dgi.base)} — total{" "}
                  {formatCurrency(dgi.grand_total)}. CN : contribution nationale ; TAP :
                  taxe d&apos;apprentissage ; TFP : formation continue ; CE : contribution
                  employeur.
                </DeclarationHeading>
                <AmountTable
                  label="Déclaration DGI mensuelle"
                  rows={dgi.lines}
                  rowKey={(line) => line.employee_id}
                  columns={[
                    {
                      header: "Salarié",
                      text: true,
                      render: (line) => line.employee,
                      total: "Total",
                    },
                    {
                      header: "Base",
                      render: (line) => formatCurrency(line.base),
                      total: formatCurrency(dgi.base),
                    },
                    {
                      header: "ITS",
                      render: (line) => formatCurrency(line.its),
                      total: formatCurrency(dgi.its),
                    },
                    {
                      header: "CN",
                      render: (line) => formatCurrency(line.contribution_nationale),
                      total: formatCurrency(dgi.contribution_nationale),
                    },
                    {
                      header: "TAP",
                      render: (line) => formatCurrency(line.apprenticeship),
                      total: formatCurrency(dgi.apprenticeship),
                    },
                    {
                      header: "TFP",
                      render: (line) => formatCurrency(line.training),
                      total: formatCurrency(dgi.training),
                    },
                    {
                      header: "CE expat.",
                      render: (line) => formatCurrency(line.ce_expatriate),
                      total: formatCurrency(dgi.ce_expatriate),
                    },
                    {
                      header: "Total",
                      strong: true,
                      render: (line) => formatCurrency(line.total),
                      total: formatCurrency(dgi.grand_total),
                    },
                  ]}
                />
              </>
            )}
          </TableShell>

          {snapshot && snapshot.line_count > 0 && (
            <TableShell>
              <details>
                <summary className="cursor-pointer px-4 py-3 text-body font-semibold text-ink">
                  Détail figé — {snapshot.line_count} ligne(s)
                </summary>
                <div className="border-t border-line">
                  <AmountTable
                    label={`Détail figé de la déclaration ${tabLabel}`}
                    rows={snapshot.lines}
                    rowKey={(line) => line.id}
                    columns={[
                      { header: "Code", text: true, render: (line) => line.code || "—" },
                      {
                        header: "Libellé",
                        text: true,
                        render: (line) => line.label || "—",
                      },
                      { header: "Base", render: (line) => formatCurrency(line.base) },
                      {
                        header: "Part salariale",
                        render: (line) => formatCurrency(line.employee_amount),
                      },
                      {
                        header: "Part patronale",
                        render: (line) => formatCurrency(line.employer_amount),
                      },
                      {
                        header: "Total",
                        strong: true,
                        render: (line) => formatCurrency(line.amount),
                      },
                    ]}
                  />
                </div>
              </details>
            </TableShell>
          )}
        </>
      )}
    </div>
  );
}
