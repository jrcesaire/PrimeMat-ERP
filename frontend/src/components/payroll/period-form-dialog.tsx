/** Fenêtre « Nouvelle période de paie ». */
"use client";

import { useEffect, useState } from "react";

import type { CalendarMonth } from "@/components/payroll/period-calendar";
import { Field } from "@/components/ui/field";
import { FormDialog } from "@/components/ui/form-dialog";
import { Input } from "@/components/ui/input";
import { useCreatePeriod } from "@/hooks/usePayroll";
import { handleApiError } from "@/lib/api/client";
import { monthPeriod, periodError } from "@/lib/payroll";
import type { PayrollPeriod } from "@/lib/types";

export function PeriodFormDialog({
  open,
  onOpenChange,
  month,
  onCreated,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Mois proposé ; par défaut, le mois en cours. */
  month?: CalendarMonth | null;
  onCreated: (period: PayrollPeriod) => void;
}) {
  const createPeriod = useCreatePeriod();
  const [form, setForm] = useState(() => monthPeriod(2000, 0));
  const [error, setError] = useState<string | null>(null);
  const year = month?.year;
  const monthNo = month?.month;

  useEffect(() => {
    if (!open) return;
    const now = new Date();
    setError(null);
    setForm(monthPeriod(year ?? now.getFullYear(), monthNo ?? now.getMonth()));
  }, [open, year, monthNo]);

  const submit = async () => {
    const invalid = periodError(form);
    setError(invalid);
    if (invalid) return;
    try {
      const period = await createPeriod.mutateAsync({
        name: form.name.trim(),
        date_start: form.date_start,
        date_end: form.date_end,
        payment_date: form.payment_date || null,
      });
      onOpenChange(false);
      onCreated(period);
    } catch (err) {
      setError(handleApiError(err).message);
    }
  };

  return (
    <FormDialog
      open={open}
      onOpenChange={onOpenChange}
      title="Nouvelle période de paie"
      description="Le mois est proposé ; ajustez les dates si votre paie est décalée."
      error={error}
      pending={createPeriod.isPending}
      submitLabel="Créer la période"
      onSubmit={submit}
    >
      <div className="grid gap-4 sm:grid-cols-3">
        <Field label="Nom" required className="sm:col-span-3">
          {({ id }) => (
            <Input
              id={id}
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              placeholder="Ex. : Paie janvier 2027"
            />
          )}
        </Field>
        <Field label="Début" required>
          {({ id }) => (
            <Input
              id={id}
              type="date"
              value={form.date_start}
              onChange={(e) => setForm({ ...form, date_start: e.target.value })}
            />
          )}
        </Field>
        <Field label="Fin" required>
          {({ id }) => (
            <Input
              id={id}
              type="date"
              value={form.date_end}
              onChange={(e) => setForm({ ...form, date_end: e.target.value })}
            />
          )}
        </Field>
        <Field label="Date de paiement">
          {({ id }) => (
            <Input
              id={id}
              type="date"
              value={form.payment_date}
              onChange={(e) => setForm({ ...form, payment_date: e.target.value })}
            />
          )}
        </Field>
      </div>
    </FormDialog>
  );
}
