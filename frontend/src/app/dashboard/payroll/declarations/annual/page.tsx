/**
 * Déclarations annuelles de paie — DISA, DASC, État 301, régularisation ITS.
 */
"use client";

import { useState } from "react";
import Link from "next/link";

import { AmountTable, DeclarationHeading } from "@/components/payroll/amount-table";
import { Notice } from "@/components/ui/notice";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { TableShell } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { Field } from "@/components/ui/field";
import { PageHeader } from "@/components/ui/page-header";
import { Select } from "@/components/ui/select";
import { RowsSkeleton } from "@/components/ui/skeleton";
import { Tabs } from "@/components/ui/tabs";
import {
  useDascDeclaration,
  useDisaDeclaration,
  useItsRegularization,
  usePayrollPeriods,
  useState301Declaration,
} from "@/hooks/usePayroll";
import { handleApiError } from "@/lib/api/client";
import {
  downloadAnnualExcel,
  printDascReturn,
  printDisaReturn,
  printItsRegularization,
  printState301Return,
} from "@/lib/api/pdf";
import { yearOptions } from "@/lib/payroll";
import { formatCurrency, formatDate, formatNumber } from "@/lib/utils";

type Tab = "disa" | "dasc" | "state301" | "its";

const TABS: { key: Tab; label: string }[] = [
  { key: "disa", label: "DISA" },
  { key: "dasc", label: "DASC" },
  { key: "state301", label: "État 301" },
  { key: "its", label: "Régularisation ITS" },
];

const EXPORT_KEY = {
  disa: "disa",
  dasc: "dasc",
  state301: "state-301",
  its: "its-regularization",
} as const;

const PRINT: Record<Tab, (year: number) => Promise<unknown>> = {
  disa: printDisaReturn,
  dasc: printDascReturn,
  state301: printState301Return,
  its: printItsRegularization,
};

export default function AnnualDeclarationsPage() {
  const currentYear = new Date().getFullYear();
  const [year, setYear] = useState(currentYear);
  const [tab, setTab] = useState<Tab>("disa");
  const [error, setError] = useState<string | null>(null);

  const { data: periods = [] } = usePayrollPeriods();
  const disaQuery = useDisaDeclaration(year);
  const dascQuery = useDascDeclaration(year);
  const state301Query = useState301Declaration(year);
  const itsQuery = useItsRegularization(year);
  const disa = disaQuery.data;
  const dasc = dascQuery.data;
  const state301 = state301Query.data;
  const its = itsQuery.data;
  const current = {
    disa: disaQuery,
    dasc: dascQuery,
    state301: state301Query,
    its: itsQuery,
  }[tab];

  const run = async (fn: () => Promise<unknown>) => {
    setError(null);
    try {
      await fn();
    } catch (err) {
      setError(handleApiError(err).message);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Déclarations annuelles"
        subtitle="DISA, DASC, État 301 et régularisation ITS de l'exercice."
        actions={
          <Link
            href="/dashboard/payroll/declarations"
            className={buttonVariants({ variant: "outline" })}
          >
            Déclarations mensuelles
          </Link>
        }
      />
      {error && <Notice tone="danger">{error}</Notice>}

      <Card className="flex flex-wrap items-end justify-between gap-4 p-5">
        <Field label="Exercice" className="w-full sm:w-40">
          {({ id }) => (
            <Select
              id={id}
              value={year}
              onChange={(e) => {
                setError(null);
                setYear(Number(e.target.value));
              }}
            >
              {yearOptions(periods, currentYear).map((option) => (
                <option key={option} value={option}>
                  {option}
                </option>
              ))}
            </Select>
          )}
        </Field>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" onClick={() => run(() => PRINT[tab](year))}>
            Exporter en PDF
          </Button>
          <Button
            variant="outline"
            onClick={() => run(async () => downloadAnnualExcel(EXPORT_KEY[tab], year))}
          >
            Exporter en Excel
          </Button>
        </div>
      </Card>

      <Tabs
        value={tab}
        onChange={(value) => {
          setError(null);
          setTab(value);
        }}
        items={TABS}
      />

      <TableShell>
        {current.isLoading && <RowsSkeleton />}
        {current.error && (
          <Notice tone="danger" className="m-4">
            {handleApiError(current.error).message}
          </Notice>
        )}
        {!current.isLoading && !current.error && !current.data && (
          <EmptyState title="Aucune donnée pour cet exercice." />
        )}

        {tab === "disa" && disa && (
          <>
            <DeclarationHeading title={`DISA ${disa.year}`}>
              {disa.employee_count} salarié(s) — brut annuel{" "}
              {formatCurrency(disa.totals.gross_annual)}.
            </DeclarationHeading>
            <AmountTable
              label={`DISA ${disa.year}`}
              emptyLabel="Aucun salaire validé sur cet exercice."
              rows={disa.lines}
              rowKey={(line) => line.employee_id}
              columns={[
                {
                  header: "Salarié",
                  text: true,
                  render: (line) => line.employee,
                  total: "Total",
                },
                {
                  header: "N° CNPS",
                  text: true,
                  render: (line) => line.cnps_number || "—",
                },
                { header: "Mois", render: (line) => line.months_worked },
                {
                  header: "Brut annuel",
                  strong: true,
                  render: (line) => formatCurrency(line.gross_annual),
                  total: formatCurrency(disa.totals.gross_annual),
                },
                {
                  header: "Base retraite",
                  render: (line) => formatCurrency(line.retirement_base),
                  total: formatCurrency(disa.totals.retirement_base),
                },
                {
                  header: "Base PF/AT/AM",
                  render: (line) => formatCurrency(line.other_branches_base),
                  total: formatCurrency(disa.totals.other_branches_base),
                },
              ]}
            />
          </>
        )}

        {tab === "dasc" && dasc && (
          <>
            <DeclarationHeading title={`DASC ${dasc.year}`}>{dasc.note}</DeclarationHeading>
            <dl className="grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-3">
              {[
                { label: "Total I — déclaré", value: dasc.total_i_declared },
                { label: "Total II — payé", value: dasc.total_ii_paid },
                { label: "Total III — dû", value: dasc.total_iii_due },
                { label: "Total IV — régularisation", value: dasc.total_iv_regularization },
                { label: "Total V — solde", value: dasc.total_v_balance },
                { label: "À payer", value: dasc.amount_due },
              ].map(({ label, value }) => (
                <div key={label} className="rounded-control bg-subtle p-3">
                  <dt className="text-small text-muted">{label}</dt>
                  <dd className="text-body font-semibold tabular-nums text-ink">
                    {formatCurrency(value)}
                  </dd>
                </div>
              ))}
            </dl>
          </>
        )}

        {tab === "state301" && state301 && (
          <>
            <DeclarationHeading title={`État 301 — ${state301.year}`}>
              Seuil {formatCurrency(state301.threshold)} — {state301.employee_count}{" "}
              salarié(s).
            </DeclarationHeading>
            <AmountTable
              label={`État 301 ${state301.year}`}
              emptyLabel="Aucun salarié au-dessus du seuil sur cet exercice."
              rows={state301.lines}
              rowKey={(line) => line.employee_id}
              columns={[
                {
                  header: "Salarié",
                  text: true,
                  render: (line) => `${line.last_name} ${line.first_name}`,
                },
                { header: "Emploi", text: true, render: (line) => line.job_title || "—" },
                {
                  header: "N° CNPS",
                  text: true,
                  render: (line) => line.cnps_number || "—",
                },
                { header: "Enfants", render: (line) => line.children },
                {
                  header: "Brut avant retraite",
                  render: (line) => formatCurrency(line.gross_before_retirement),
                },
                {
                  header: "Brut après retraite",
                  render: (line) => formatCurrency(line.gross_after_retirement),
                },
                {
                  header: "ITS retenu",
                  strong: true,
                  render: (line) => formatCurrency(line.its_withheld),
                },
              ]}
            />
            {state301.departed.length > 0 && (
              <div className="border-t border-line">
                <h3 className="px-4 py-3 text-body font-semibold text-ink">
                  Salariés sortis
                </h3>
                <AmountTable
                  label="Salariés sortis"
                  rows={state301.departed}
                  rowKey={(line) => line.employee_id}
                  columns={[
                    { header: "Salarié", text: true, render: (line) => line.employee },
                    {
                      header: "Départ",
                      text: true,
                      render: (line) => formatDate(line.departure_date),
                    },
                    { header: "Salaire", render: (line) => formatCurrency(line.salary) },
                    {
                      header: "Indemnités",
                      render: (line) => formatCurrency(line.termination_amount),
                    },
                  ]}
                />
              </div>
            )}
          </>
        )}

        {tab === "its" && its && (
          <>
            <DeclarationHeading title={`Régularisation ITS — ${its.year}`}>
              Méthode : {its.method}. À valider avec la DGI avant production.
            </DeclarationHeading>
            <AmountTable
              label={`Régularisation ITS ${its.year}`}
              emptyLabel="Aucun salaire validé sur cet exercice."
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
                { header: "Mois", render: (line) => line.months },
                {
                  header: "Brut annuel",
                  render: (line) => formatCurrency(line.gross_annual),
                },
                {
                  header: "Retenu",
                  render: (line) => formatCurrency(line.its_withheld),
                  total: formatCurrency(its.total_withheld),
                },
                {
                  header: "Dû",
                  render: (line) => formatCurrency(line.its_due),
                  total: formatCurrency(its.total_due),
                },
                {
                  header: "Ajustement",
                  strong: true,
                  render: (line) => formatCurrency(line.adjustment),
                  total: formatCurrency(its.total_adjustment),
                },
              ]}
            />
          </>
        )}
      </TableShell>
    </div>
  );
}
