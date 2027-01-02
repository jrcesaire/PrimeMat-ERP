/**
 * Saisie ou correction d'une dépense, avec l'écriture comptable qui en résulte.
 */
"use client";

import { useEffect, useState } from "react";
import Link from "next/link";

import { EntryLines } from "@/components/expenses/entry-lines";
import { TreasuryFields, type TreasuryValue } from "@/components/expenses/treasury-fields";
import { Field } from "@/components/ui/field";
import { FormScreen } from "@/components/ui/form-screen";
import { Input } from "@/components/ui/input";
import { NumberInput } from "@/components/ui/number-input";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { usePartners } from "@/hooks/useCRM";
import {
  useExpenseCategories,
  useExpenseOptions,
  useExpensePreview,
  useSaveExpense,
} from "@/hooks/useExpenses";
import {
  CREDIT,
  expenseError,
  groupCategories,
  serverMessage,
  treasuryFor,
  type Expense,
  type ExpensePayload,
} from "@/lib/expenses";
import { selectable } from "@/lib/archive";

const ACCEPTED = "application/pdf,image/jpeg,image/png,image/webp";

/** Date du jour à l'heure locale. */
export function today(): string {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60_000).toISOString().slice(0, 10);
}

interface Draft {
  label: string;
  categoryId: number;
  amount: number;
  tax: number;
  date: string;
  supplierId: number | null;
  piece: string;
  notes: string;
}

const draftOf = (expense?: Expense): Draft => ({
  label: expense?.label ?? "",
  categoryId: expense?.category_id ?? 0,
  amount: expense?.amount ?? 0,
  tax: expense?.tax_amount ?? 0,
  date: expense?.expense_date ?? today(),
  supplierId: expense?.supplier_id ?? null,
  piece: expense?.piece_number ?? "",
  notes: expense?.notes ?? "",
});

interface ExpenseFormProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  routed?: boolean;
  /** Dépense à corriger ; absente, une nouvelle est créée. */
  expense?: Expense;
  /** `warning` : la dépense est enregistrée, mais pas son justificatif. */
  onSaved: (expense: Expense, warning: string | null) => void;
}

export function ExpenseForm(props: ExpenseFormProps) {
  // Remonté à chaque ouverture : la saisie repart toujours d'une page propre.
  return props.open ? <OpenForm {...props} /> : null;
}

function OpenForm({ open, onOpenChange, routed, expense, onSaved }: ExpenseFormProps) {
  const { data: categories = [] } = useExpenseCategories();
  const { data: options } = useExpenseOptions();
  const { data: suppliers = [] } = usePartners("supplier");
  const save = useSaveExpense();

  const [draft, setDraft] = useState(() => draftOf(expense));
  const [treasury, setTreasury] = useState<TreasuryValue | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState<string | null>(null);
  const set = (changes: Partial<Draft>) => {
    setError(null);
    setDraft((current) => ({ ...current, ...changes }));
  };

  // Le compte proposé dépend des comptes de trésorerie, lus sur le serveur.
  useEffect(() => {
    if (!options || treasury) return;
    const method = expense?.payment_method ?? "cash";
    const accounts = treasuryFor(options, method);
    const current = expense
      ? accounts.find((account) => account.account_code === expense.treasury_account)
      : accounts[0];
    setTreasury({ method, accountId: current?.id ?? null });
  }, [options, treasury, expense]);

  const payment = treasury ?? { method: expense?.payment_method ?? "cash", accountId: null };
  const payload: ExpensePayload = {
    label: draft.label.trim(),
    category_id: draft.categoryId,
    amount: draft.amount,
    tax_amount: options?.vat_allowed ? draft.tax : 0,
    expense_date: draft.date,
    payment_method: payment.method,
    treasury_account_id: payment.accountId,
    supplier_id: draft.supplierId,
    piece_number: draft.piece.trim() || null,
    notes: draft.notes.trim() || null,
  };
  const complete = !!treasury && !expenseError({ ...payload, label: payload.label || "—" });
  const preview = useExpensePreview(
    // Le libellé et les notes ne changent pas les comptes.
    complete ? { ...payload, label: "Aperçu", notes: null, piece_number: null } : null,
  );

  const submit = async () => {
    const problem = expenseError(payload);
    setError(problem);
    if (problem) return;
    try {
      const saved = await save.mutateAsync({ id: expense?.id, data: payload, file });
      onOpenChange(false);
      onSaved(
        saved.expense,
        saved.fileError
          ? `${saved.expense.reference} est enregistrée, mais pas son justificatif : ${serverMessage(
              saved.fileError, "l'envoi a échoué.",
            )}`
          : null,
      );
    } catch (failure) {
      setError(serverMessage(failure, "L'enregistrement a échoué. Réessayez."));
    }
  };

  const usable = categories.filter((row) => row.is_active || row.id === expense?.category_id);

  return (
    <FormScreen
      open={open}
      onOpenChange={onOpenChange}
      routed={routed}
      title={expense ? `Corriger ${expense.reference}` : "Nouvelle dépense"}
      description={
        expense
          ? "L'écriture actuelle est annulée puis refaite ; l'historique garde les deux."
          : undefined
      }
      size="lg"
      error={error}
      pending={save.isPending}
      submitDisabled={!treasury}
      submitLabel={expense ? "Enregistrer la correction" : "Enregistrer la dépense"}
      onSubmit={submit}
    >
      <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field label="Libellé" required className="sm:col-span-2">
            {({ id }) => (
              <Input
                id={id}
                value={draft.label}
                maxLength={200}
                onChange={(event) => set({ label: event.target.value })}
                placeholder="Ex. : Gasoil du camion"
              />
            )}
          </Field>
          <Field
            label="Catégorie"
            required
            hint={
              expense && !expense.category_id
                ? `Ancienne catégorie : ${expense.category}`
                : undefined
            }
          >
            {({ id, describedBy }) => (
              <Select
                id={id}
                aria-describedby={describedBy}
                value={draft.categoryId || ""}
                onChange={(event) => set({ categoryId: Number(event.target.value) })}
              >
                <option value="" disabled>Choisir…</option>
                {groupCategories(usable).map(([group, rows]) => (
                  <optgroup key={group} label={group}>
                    {rows.map((row) => (
                      <option key={row.id} value={row.id}>
                        {row.name} ({row.account_code})
                      </option>
                    ))}
                  </optgroup>
                ))}
              </Select>
            )}
          </Field>
          <Field label="Date" required>
            {({ id }) => (
              <Input
                id={id}
                type="date"
                value={draft.date}
                onChange={(event) => set({ date: event.target.value })}
              />
            )}
          </Field>
          <Field label="Montant total" required>
            {({ id }) => (
              <NumberInput
                id={id}
                min={0}
                value={draft.amount || ""}
                onChange={(amount) => set({ amount })}
                placeholder="0"
              />
            )}
          </Field>
          {options?.vat_allowed ? (
            <Field label="Dont TVA récupérable">
              {({ id }) => (
                <NumberInput
                  id={id}
                  min={0}
                  value={draft.tax || ""}
                  onChange={(tax) => set({ tax })}
                  placeholder="0"
                />
              )}
            </Field>
          ) : (
            <div className="hidden sm:block" />
          )}
          <TreasuryFields value={payment} onChange={setTreasury} options={options} allowCredit />
          {payment.method === CREDIT && <div className="hidden sm:block" />}
          <Field label="Fournisseur" required={payment.method === CREDIT}>
            {({ id }) => (
              <Select
                id={id}
                value={draft.supplierId ?? ""}
                onChange={(event) => set({ supplierId: Number(event.target.value) || null })}
              >
                <option value="">Aucun</option>
                {selectable(suppliers, draft.supplierId).map((supplier) => (
                  <option key={supplier.id} value={supplier.id}>{supplier.name}</option>
                ))}
              </Select>
            )}
          </Field>
          <Field label="N° de facture ou de reçu">
            {({ id }) => (
              <Input
                id={id}
                value={draft.piece}
                maxLength={60}
                onChange={(event) => set({ piece: event.target.value })}
              />
            )}
          </Field>
          <Field
            label="Justificatif"
            hint={
              expense?.attachment_name
                ? `Remplace « ${expense.attachment_name} »`
                : "PDF ou photo, 8 Mo au plus"
            }
            className="sm:col-span-2"
          >
            {({ id, describedBy }) => (
              <Input
                id={id}
                type="file"
                accept={ACCEPTED}
                aria-describedby={describedBy}
                className="h-auto"
                onChange={(event) => setFile(event.target.files?.[0] ?? null)}
              />
            )}
          </Field>
          <Field label="Notes" className="sm:col-span-2">
            {({ id }) => (
              <Textarea
                id={id}
                rows={2}
                value={draft.notes}
                maxLength={500}
                onChange={(event) => set({ notes: event.target.value })}
              />
            )}
          </Field>
        </div>
        <div className="space-y-4">
          <section aria-label="Écriture comptable" className="rounded-control border border-line p-4 lg:sticky lg:top-0">
            <h2 className="text-body font-semibold text-ink">Écriture comptable</h2>
            <div aria-live="polite" className="mt-2 min-h-[7.5rem]">
              {!complete ? (
                <p className="text-body text-muted">
                  Choisissez la catégorie et le montant pour voir les comptes utilisés.
                </p>
              ) : preview.error ? (
                <p className="text-body text-danger">
                  {serverMessage(preview.error, "Aperçu indisponible.")}
                </p>
              ) : (
                preview.data && (
                  <div className={preview.stale ? "opacity-60" : undefined}>
                    <EntryLines lines={preview.data.lines} caption="Aperçu de l'écriture" />
                    {preview.data.needs_approval && (
                      <p className="mt-2 text-body text-warning">
                        Cette dépense sera comptabilisée après l&apos;accord d&apos;un responsable.
                      </p>
                    )}
                  </div>
                )
              )}
            </div>
          </section>
          <p className="text-small text-muted">
            Les salaires se saisissent dans{" "}
            <Link className="text-primary underline" href="/dashboard/payroll">Paie</Link> et les
            marchandises dans{" "}
            <Link className="text-primary underline" href="/dashboard/purchases">Achats</Link>.
          </p>
        </div>
      </div>
    </FormScreen>
  );
}
