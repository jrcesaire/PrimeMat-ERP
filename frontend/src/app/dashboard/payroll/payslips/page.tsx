/**
 * Bulletins de paie — calcul, validation, impression (PDF).
 */
"use client";

import { useEffect, useState } from "react";
import { Calculator, CheckCircle2, FileText, Plus } from "lucide-react";

import { Notice } from "@/components/ui/notice";
import { StatePill } from "@/components/payroll/state-pill";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { EntityTable, type EntityColumn } from "@/components/ui/entity-table";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { NumberInput } from "@/components/ui/number-input";
import { PageHeader } from "@/components/ui/page-header";
import { RowActions } from "@/components/shared/row-actions";
import {
  useAddPayslipInput,
  useComputePayslip,
  usePayslipsPage,
  useValidatePayslip,
} from "@/hooks/usePayroll";
import { handleApiError } from "@/lib/api/client";
import { printPayslip } from "@/lib/api/pdf";
import { inputCodeFromLabel, PAYSLIP_STATES } from "@/lib/payroll";
import { NO_SORT, type SortState } from "@/lib/table";
import type { PayrollPayslip } from "@/lib/types";
import { formatCurrency, formatDate } from "@/lib/utils";

/** Taille de page de la liste (alignée sur les autres listes). */
const PAYSLIP_PAGE_SIZE = 20;

const EMPTY_PRIME = { name: "", code: "", amount: 0 };

export default function PayslipsPage() {
  const compute = useComputePayslip();
  const validate = useValidatePayslip();
  const addInput = useAddPayslipInput();
  const confirm = useConfirm();
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [primeFor, setPrimeFor] = useState<PayrollPayslip | null>(null);
  const [prime, setPrime] = useState({ ...EMPTY_PRIME });
  const [primeErrors, setPrimeErrors] = useState<{
    name?: string;
    amount?: string;
    form?: string;
  }>({});

  // Liste paginée, tri serveur (lot L1)
  const [sort, setSort] = useState<SortState>(NO_SORT);
  const [page, setPage] = useState(1);

  const { data: payslipPage, isLoading, error: loadError } = usePayslipsPage({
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

  const run = async (fn: () => Promise<unknown>, success?: string) => {
    setError(null);
    setNotice(null);
    try {
      await fn();
      if (success) setNotice(success);
    } catch (err) {
      setError(handleApiError(err).message);
    }
  };

  const openPrime = (payslip: PayrollPayslip) => {
    setPrime({ ...EMPTY_PRIME });
    setPrimeErrors({});
    setPrimeFor(payslip);
  };

  const submitPrime = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!primeFor) return;
    const name = prime.name.trim();
    const code = prime.code.trim() || inputCodeFromLabel(name);
    const errors = {
      name: code ? undefined : "Indiquez le libellé de la prime.",
      amount: prime.amount > 0 ? undefined : "Indiquez un montant supérieur à zéro.",
    };
    setPrimeErrors(errors);
    if (errors.name || errors.amount) return;
    try {
      await addInput.mutateAsync({
        id: primeFor.id,
        input_code: code,
        name: name || code,
        amount: prime.amount,
      });
      setError(null);
      setNotice(`Prime ajoutée au bulletin ${primeFor.number}, recalculé.`);
      setPrimeFor(null);
    } catch (err) {
      setPrimeErrors({ form: handleApiError(err).message });
    }
  };

  const validateOne = async (payslip: PayrollPayslip) => {
    const { confirmed } = await confirm({
      title: `Valider le bulletin ${payslip.number} ?`,
      description: `${payslip.employee_name ?? "Salarié"} — net à payer ${formatCurrency(payslip.net_wage)}. Le bulletin est comptabilisé et n'est plus modifiable.`,
      confirmLabel: "Valider le bulletin",
      cancelLabel: "Annuler",
      tone: "warning",
    });
    if (!confirmed) return;
    await run(
      () => validate.mutateAsync(payslip.id),
      `Bulletin ${payslip.number} validé et comptabilisé.`,
    );
  };

  const payslipColumns: EntityColumn<PayrollPayslip>[] = [
    {
      key: "number",
      header: "N°",
      sortable: true,
      render: (payslip) => (
        <span className="whitespace-nowrap tabular-nums text-small text-muted">
          {payslip.number}
        </span>
      ),
    },
    {
      key: "employee",
      header: "Salarié",
      render: (payslip) => (
        <span className="font-medium">{payslip.employee_name || "—"}</span>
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
        <span className="whitespace-nowrap tabular-nums">{formatCurrency(payslip.gross)}</span>
      ),
    },
    {
      key: "total_deductions",
      header: "Retenues",
      align: "right",
      render: (payslip) => (
        <span className="whitespace-nowrap tabular-nums">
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
        <span className="whitespace-nowrap font-semibold tabular-nums">
          {formatCurrency(payslip.net_wage)}
        </span>
      ),
    },
    {
      key: "state",
      header: "État",
      sortable: true,
      render: (payslip) => <StatePill states={PAYSLIP_STATES} state={payslip.state} />,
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
      {error && <Notice tone="danger">{error}</Notice>}
      {notice && <Notice tone="success">{notice}</Notice>}

      <EntityTable
        columns={payslipColumns}
        rows={payslipRows}
        rowKey={(payslip) => payslip.id}
        loading={isLoading}
        error={loadError ? handleApiError(loadError).message : null}
        emptyLabel="Aucun bulletin. Générez un lot depuis « Périodes & lots »."
        rowActions={(payslip) => (
          <RowActions
            label={`Actions pour le bulletin ${payslip.number}`}
            actions={[
              {
                key: "compute",
                label: "Recalculer",
                icon: <Calculator className="h-4 w-4" />,
                onSelect: () =>
                  run(
                    () => compute.mutateAsync(payslip.id),
                    `Bulletin ${payslip.number} recalculé.`,
                  ),
                hidden: payslipLocked(payslip),
              },
              {
                key: "prime",
                label: "Ajouter une prime",
                icon: <Plus className="h-4 w-4" />,
                onSelect: () => openPrime(payslip),
                hidden: payslipLocked(payslip),
              },
              {
                key: "validate",
                label: "Valider le bulletin",
                icon: <CheckCircle2 className="h-4 w-4" />,
                onSelect: () => void validateOne(payslip),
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
      <p className="text-small text-muted">
        Ajoutez les primes et indemnités imposables avant la validation, avec
        « Ajouter une prime » dans le menu du bulletin.
      </p>

      <Dialog
        open={primeFor !== null}
        onOpenChange={(open) => {
          if (!open) setPrimeFor(null);
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Ajouter une prime</DialogTitle>
            <DialogDescription>
              Bulletin {primeFor?.number}
              {primeFor?.employee_name ? ` — ${primeFor.employee_name}` : ""}. Le
              bulletin est recalculé aussitôt.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={submitPrime} noValidate className="space-y-4">
            <Field label="Libellé" required error={primeErrors.name}>
              {({ id, describedBy, invalid }) => (
                <Input
                  id={id}
                  aria-describedby={describedBy}
                  invalid={invalid}
                  placeholder="ex. Prime de rendement"
                  value={prime.name}
                  onChange={(e) => setPrime({ ...prime, name: e.target.value })}
                />
              )}
            </Field>
            <Field label="Montant (FCFA)" required error={primeErrors.amount}>
              {({ id, describedBy, invalid }) => (
                <NumberInput
                  id={id}
                  aria-describedby={describedBy}
                  aria-invalid={invalid || undefined}
                  className={invalid ? "border-danger" : undefined}
                  placeholder="ex. 25000"
                  value={prime.amount || ""}
                  onChange={(amount) => setPrime({ ...prime, amount })}
                />
              )}
            </Field>
            <Field
              label="Code"
              hint="Laissez vide pour le déduire du libellé. Deux primes d'un même bulletin doivent avoir des codes différents : la seconde remplace sinon la première."
            >
              {({ id, describedBy }) => (
                <Input
                  id={id}
                  aria-describedby={describedBy}
                  placeholder={inputCodeFromLabel(prime.name) || "ex. PRIME_TRANSPORT"}
                  value={prime.code}
                  onChange={(e) => setPrime({ ...prime, code: e.target.value })}
                />
              )}
            </Field>
            {primeErrors.form && <Notice tone="danger">{primeErrors.form}</Notice>}
            <DialogFooter>
              <DialogClose asChild>
                <Button type="button" variant="outline">
                  Annuler
                </Button>
              </DialogClose>
              <Button type="submit" loading={addInput.isPending}>
                Ajouter la prime
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
