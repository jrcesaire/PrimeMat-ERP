/**
 * Bulletins de paie — calcul, validation, impression (PDF).
 */
"use client";

import { useEffect, useState } from "react";
import { Calculator, CheckCircle2, FileText, Plus } from "lucide-react";

import { EntityTable, type EntityColumn } from "@/components/ui/entity-table";
import { PageHeader } from "@/components/ui/page-header";
import { RowActions } from "@/components/shared/row-actions";
import {
  useAddPayslipInput,
  useComputePayslip,
  usePayslipsPage,
  useValidatePayslip,
} from "@/hooks/usePayroll";
import { printPayslip } from "@/lib/api/pdf";
import { NO_SORT, type SortState } from "@/lib/table";
import type { PayrollPayslip } from "@/lib/types";
import { formatCurrency, formatDate } from "@/lib/utils";

/** Taille de page de la liste (alignée sur les autres listes). */
const PAYSLIP_PAGE_SIZE = 20;

function apiDetail(err: unknown, fallback: string): string {
  const detail = (err as { response?: { data?: { detail?: string } } })
    ?.response?.data?.detail;
  return typeof detail === "string" ? detail : fallback;
}

const STATE_LABEL: Record<string, string> = {
  draft: "Brouillon",
  verify: "À valider",
  done: "Validé",
  paid: "Payé",
  cancelled: "Annulé",
};

export default function PayslipsPage() {
  const compute = useComputePayslip();
  const validate = useValidatePayslip();
  const addInput = useAddPayslipInput();
  const [error, setError] = useState<string | null>(null);

  // Liste paginée, tri serveur (lot L1)
  const [sort, setSort] = useState<SortState>(NO_SORT);
  const [page, setPage] = useState(1);

  const { data: payslipPage, isLoading } = usePayslipsPage({
    page,
    pageSize: PAYSLIP_PAGE_SIZE,
    sort: sort.key,
    order: sort.direction,
  });

  useEffect(() => {
    setPage(1);
  }, [sort.key, sort.direction]);

  const payslipRows = payslipPage?.items ?? [];
  const total = payslipPage?.total ?? 0;
  const pageCount = Math.max(1, Math.ceil(total / PAYSLIP_PAGE_SIZE));

  const run = async (fn: () => Promise<unknown>) => {
    setError(null);
    try {
      await fn();
    } catch (err) {
      setError(apiDetail(err, "Action impossible."));
    }
  };

  const addPrime = async (id: number) => {
    const code = window.prompt("Code de l'élément variable (ex. PRIME_TRANSPORT)");
    if (!code) return;
    const label = window.prompt("Libellé") || code;
    const amount = Number(window.prompt("Montant (FCFA)") || "0");
    await run(() => addInput.mutateAsync({ id, input_code: code, name: label, amount }));
  };

  const payslipColumns: EntityColumn<PayrollPayslip>[] = [
    {
      key: "number",
      header: "N°",
      sortable: true,
      render: (payslip) => (
        <span className="font-mono text-small text-muted">{payslip.number}</span>
      ),
    },
    {
      key: "date_from",
      header: "Période",
      sortable: true,
      render: (payslip) => (
        <span className="whitespace-nowrap text-small text-muted">
          {formatDate(payslip.date_from)} → {formatDate(payslip.date_to)}
        </span>
      ),
    },
    {
      key: "gross",
      header: "Brut",
      align: "right",
      sortable: true,
      render: (payslip) => (
        <span className="tabular-nums text-ink">{formatCurrency(payslip.gross)}</span>
      ),
    },
    {
      key: "total_deductions",
      header: "Retenues",
      align: "right",
      render: (payslip) => (
        <span className="tabular-nums text-warning">
          {formatCurrency(payslip.total_deductions)}
        </span>
      ),
    },
    {
      key: "net_wage",
      header: "Net",
      align: "right",
      sortable: true,
      render: (payslip) => (
        <span className="tabular-nums font-semibold text-ink">
          {formatCurrency(payslip.net_wage)}
        </span>
      ),
    },
    {
      key: "state",
      header: "État",
      sortable: true,
      render: (payslip) => (
        <span className="inline-flex rounded-chip bg-subtle px-2 py-0.5 text-micro font-medium text-muted">
          {STATE_LABEL[payslip.state] ?? payslip.state}
        </span>
      ),
    },
  ];

  const payslipLocked = (payslip: PayrollPayslip) =>
    payslip.state === "done" || payslip.state === "paid";

  return (
    <div className="space-y-6">
      <PageHeader
        title="Bulletins de paie"
        subtitle="Calculez, validez et imprimez les bulletins. Un bulletin validé est comptabilisé."
      />
      {error && (
        <div className="rounded-control bg-danger-soft px-4 py-2 text-body text-danger">{error}</div>
      )}

      <EntityTable
        columns={payslipColumns}
        rows={payslipRows}
        rowKey={(payslip) => payslip.id}
        loading={isLoading}
        emptyLabel="Aucun bulletin. Générez un lot depuis « Périodes & lots »."
        rowActions={(payslip) => (
          <RowActions
            actions={[
              {
                key: "compute",
                label: "Calculer",
                icon: <Calculator className="h-4 w-4" />,
                onSelect: () => run(() => compute.mutateAsync(payslip.id)),
                hidden: payslipLocked(payslip),
              },
              {
                key: "prime",
                label: "Ajouter une prime",
                icon: <Plus className="h-4 w-4" />,
                onSelect: () => addPrime(payslip.id),
                hidden: payslipLocked(payslip),
              },
              {
                key: "validate",
                label: "Valider le bulletin",
                icon: <CheckCircle2 className="h-4 w-4" />,
                onSelect: () => run(() => validate.mutateAsync(payslip.id)),
                hidden: payslipLocked(payslip),
              },
              {
                key: "pdf",
                label: "Imprimer le bulletin",
                icon: <FileText className="h-4 w-4" />,
                onSelect: () => run(() => printPayslip(payslip.id)),
                hidden: payslip.state === "draft",
                separatorBefore: true,
              },
            ]}
          />
        )}
        sort={sort}
        onSortChange={setSort}
        page={page}
        pageCount={pageCount}
        total={total}
        onPageChange={setPage}
      />
      <p className="text-small text-faint">
        Le bulletin est généré au format PDF (A4). Ajoutez les primes/indemnités
        imposables via « + Prime » avant validation.
      </p>
    </div>
  );
}
