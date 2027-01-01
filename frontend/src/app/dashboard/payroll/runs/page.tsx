/**
 * Périodes de paie & lots de bulletins — création, génération, validation, paiement.
 *
 * Le lot est renvoyé avec sa période : son état et l'étape suivante restent
 * affichés après un rechargement. Une seule action est proposée à la fois.
 */
"use client";

import { useState } from "react";
import Link from "next/link";

import { Notice } from "@/components/ui/notice";
import { PeriodFormDialog } from "@/components/payroll/period-form-dialog";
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
import { PageHeader } from "@/components/ui/page-header";
import { Select } from "@/components/ui/select";
import {
  useGenerateRun,
  usePayRun,
  usePayrollPeriods,
  useValidateRun,
} from "@/hooks/usePayroll";
import { handleApiError } from "@/lib/api/client";
import { RUN_STATES } from "@/lib/payroll";
import type { PayrollPeriod } from "@/lib/types";
import { formatCurrency, formatDate } from "@/lib/utils";

/** Date du jour au format des champs `date`, dans le fuseau de l'utilisateur. */
const today = () => new Date().toLocaleDateString("sv-SE");

export default function RunsPage() {
  const { data: periods = [], isLoading, error: loadError } = usePayrollPeriods();
  const generateRun = useGenerateRun();
  const validateRun = useValidateRun();
  const payRun = usePayRun();
  const confirm = useConfirm();

  const [adding, setAdding] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [paying, setPaying] = useState<PayrollPeriod | null>(null);
  const [payment, setPayment] = useState<{ treasury: "bank" | "cash" | "mobile_money"; date: string }>({
    treasury: "bank",
    date: "",
  });
  const [paymentError, setPaymentError] = useState<string | null>(null);

  const run = async (fn: () => Promise<string>) => {
    setError(null);
    setNotice(null);
    try {
      setNotice(await fn());
    } catch (err) {
      setError(handleApiError(err).message);
    }
  };

  const generate = (period: PayrollPeriod) =>
    run(async () => {
      const created = await generateRun.mutateAsync(period.id);
      return `Lot ${created.reference} généré pour « ${period.name} ».`;
    });

  const validate = async (period: PayrollPeriod) => {
    const lot = period.run;
    if (!lot) return;
    const { confirmed } = await confirm({
      title: `Valider le lot ${lot.reference} ?`,
      description: `${lot.payslip_count} bulletin(s) seront validés et comptabilisés, pour un net à payer de ${formatCurrency(lot.total_net)}.`,
      confirmLabel: "Valider le lot",
      cancelLabel: "Annuler",
      tone: "warning",
    });
    if (!confirmed) return;
    await run(async () => {
      await validateRun.mutateAsync(lot.id);
      return `Lot ${lot.reference} validé et comptabilisé.`;
    });
  };

  const openPayment = (period: PayrollPeriod) => {
    setPaymentError(null);
    setPayment({ treasury: "bank", date: period.payment_date || today() });
    setPaying(period);
  };

  const submitPayment = async (event: React.FormEvent) => {
    event.preventDefault();
    const lot = paying?.run;
    if (!lot) return;
    setPaymentError(null);
    setNotice(null);
    try {
      await payRun.mutateAsync({
        runId: lot.id,
        treasury: payment.treasury,
        paymentDate: payment.date,
      });
      setPaying(null);
      setError(null);
      setNotice(`Lot ${lot.reference} payé : ${formatCurrency(lot.total_net)}.`);
    } catch (err) {
      setPaymentError(handleApiError(err).message);
    }
  };

  const columns: EntityColumn<PayrollPeriod>[] = [
    {
      key: "name",
      header: "Période",
      render: (period) => (
        <>
          <span className="font-medium">{period.name}</span>
          <span className="block whitespace-nowrap text-small text-muted">
            {formatDate(period.date_start)} → {formatDate(period.date_end)}
          </span>
        </>
      ),
    },
    {
      key: "payment_date",
      header: "Paiement prévu",
      render: (period) => formatDate(period.payment_date),
    },
    {
      key: "run",
      header: "Lot",
      render: ({ run: lot }) =>
        lot ? (
          <>
            <span className="whitespace-nowrap tabular-nums text-small text-muted">
              {lot.reference}
            </span>
            <span className="block whitespace-nowrap text-small text-muted">
              {lot.payslip_count} bulletin(s)
            </span>
          </>
        ) : (
          <span className="text-muted">Non généré</span>
        ),
    },
    {
      key: "total_net",
      header: "Net à payer",
      align: "right",
      render: ({ run: lot }) => (
        <span className="whitespace-nowrap font-semibold tabular-nums">
          {lot ? formatCurrency(lot.total_net) : "—"}
        </span>
      ),
    },
    {
      key: "state",
      header: "État",
      render: ({ run: lot }) =>
        lot ? <StatePill states={RUN_STATES} state={lot.state} /> : "—",
    },
    {
      key: "actions",
      header: "Étape suivante",
      align: "right",
      render: (period) => {
        const lot = period.run;
        if (!lot) {
          return (
            <Button
              variant="outline"
              size="sm"
              aria-label={`Générer le lot de ${period.name}`}
              loading={generateRun.isPending && generateRun.variables === period.id}
              onClick={() => generate(period)}
            >
              Générer le lot
            </Button>
          );
        }
        if (lot.state === "draft") {
          return (
            <Button
              size="sm"
              aria-label={`Valider le lot ${lot.reference}`}
              loading={validateRun.isPending && validateRun.variables === lot.id}
              onClick={() => validate(period)}
            >
              Valider
            </Button>
          );
        }
        if (lot.state === "validated") {
          return (
            <Button
              size="sm"
              aria-label={`Payer le lot ${lot.reference}`}
              onClick={() => openPayment(period)}
            >
              Payer
            </Button>
          );
        }
        return <span className="text-muted">Terminé</span>;
      },
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Périodes & lots de paie"
        subtitle="Créez une période, générez son lot (un bulletin par contrat actif), validez-le puis payez-le."
        actions={<Button onClick={() => setAdding(true)}>Nouvelle période</Button>}
      />
      {error && <Notice tone="danger">{error}</Notice>}
      {notice && <Notice tone="success">{notice}</Notice>}

      <PeriodFormDialog
        open={adding}
        onOpenChange={setAdding}
        onCreated={(period) => {
          setError(null);
          setNotice(`Période « ${period.name} » créée. Générez son lot de bulletins.`);
        }}
      />

      <EntityTable
        columns={columns}
        rows={periods}
        rowKey={(period) => period.id}
        loading={isLoading}
        error={loadError ? handleApiError(loadError).message : null}
        emptyLabel="Aucune période. Créez la première avec « Nouvelle période »."
      />
      <p className="text-small text-muted">
        Le détail de chaque bulletin se consulte dans{" "}
        <Link
          href="/dashboard/payroll/payslips"
          className="text-primary underline underline-offset-2"
        >
          Bulletins de paie
        </Link>
        .
      </p>

      <Dialog
        open={paying !== null}
        onOpenChange={(open) => {
          if (!open) setPaying(null);
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Payer le lot {paying?.run?.reference}</DialogTitle>
            <DialogDescription>
              Net à payer : {formatCurrency(paying?.run?.total_net)} pour{" "}
              {paying?.run?.payslip_count} bulletin(s). L&apos;écriture de paiement est
              passée en comptabilité.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={submitPayment} className="space-y-4">
            <Field label="Payé depuis">
              {({ id }) => (
                <Select
                  id={id}
                  value={payment.treasury}
                  onChange={(e) =>
                    setPayment({
                      ...payment,
                      treasury: e.target.value as typeof payment.treasury,
                    })
                  }
                >
                  <option value="bank">Banque</option>
                  <option value="cash">Caisse</option>
                  <option value="mobile_money">Mobile Money</option>
                </Select>
              )}
            </Field>
            <Field label="Date de paiement" required>
              {({ id }) => (
                <Input
                  id={id}
                  type="date"
                  required
                  value={payment.date}
                  onChange={(e) => setPayment({ ...payment, date: e.target.value })}
                />
              )}
            </Field>
            {paymentError && <Notice tone="danger">{paymentError}</Notice>}
            <DialogFooter>
              <DialogClose asChild>
                <Button type="button" variant="outline">
                  Annuler
                </Button>
              </DialogClose>
              <Button type="submit" loading={payRun.isPending}>
                Enregistrer le paiement
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
