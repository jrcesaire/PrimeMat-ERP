/**
 * Détail d'une dépense : écritures, règlement, correction, annulation.
 */
"use client";

import { use, useRef, useState } from "react";
import Link from "next/link";
import { AlertTriangle, ArrowLeft, Paperclip } from "lucide-react";

import { DocumentHistoryPanel } from "@/components/documents/document-history";
import { EntryLines } from "@/components/expenses/entry-lines";
import { ExpenseForm, today } from "@/components/expenses/expense-form";
import { TreasuryFields, type TreasuryValue } from "@/components/expenses/treasury-fields";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useConfirm } from "@/components/ui/confirm";
import { Field } from "@/components/ui/field";
import { FormDialog } from "@/components/ui/form-dialog";
import { Input } from "@/components/ui/input";
import { Notice } from "@/components/ui/notice";
import { RowsSkeleton } from "@/components/ui/skeleton";
import { usePermission } from "@/hooks/useAuth";
import {
  openAttachment,
  useExpense,
  useExpenseAction,
  useExpenseEntries,
  useExpenseOptions,
  type ExpenseAction,
} from "@/hooks/useExpenses";
import {
  expenseState,
  methodLabel,
  serverMessage,
  STATES,
  treasuryFor,
} from "@/lib/expenses";
import { formatCurrency, formatDate } from "@/lib/utils";

function Info({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-small text-muted">{label}</dt>
      <dd className="break-words text-body font-medium text-ink">{children}</dd>
    </div>
  );
}

export default function ExpenseDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const id = Number(use(params).id) || 0;
  const { data: expense, isLoading, dataUpdatedAt } = useExpense(id);
  const { data: entries = [] } = useExpenseEntries(id);
  const { data: options } = useExpenseOptions();
  const action = useExpenseAction(id);
  const can = usePermission();
  const confirm = useConfirm();

  const [dialog, setDialog] = useState<"edit" | "settle" | "cancel" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const [payment, setPayment] = useState<TreasuryValue>({ method: "cash", accountId: null });
  const [paidOn, setPaidOn] = useState("");
  const fileInput = useRef<HTMLInputElement>(null);

  if (isLoading) return <RowsSkeleton />;
  if (!expense) {
    return (
      <p className="p-6 text-body text-muted">Dépense introuvable (ou accès refusé).</p>
    );
  }

  const state = expenseState(expense);
  const settled = expense.on_credit && !!expense.paid_on;
  const canEdit = can("expense:edit") && state !== "cancelled";

  const run = async (request: ExpenseAction) => {
    setError(null);
    try {
      await action.mutateAsync(request);
      setDialog(null);
    } catch (failure) {
      setError(serverMessage(failure, "L'action a échoué. Réessayez."));
    }
  };
  const openDialog = (next: "edit" | "settle" | "cancel") => {
    setError(null);
    setReason("");
    if (next === "settle") {
      setPayment({ method: "cash", accountId: treasuryFor(options, "cash")[0]?.id ?? null });
      setPaidOn(today());
    }
    setDialog(next);
  };
  const ask = async (title: string, description: string, label: string, request: ExpenseAction) => {
    const { confirmed } = await confirm({
      title, description, confirmLabel: label, cancelLabel: "Revenir", tone: "warning",
    });
    if (confirmed) await run(request);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <Link href="/dashboard/expenses" className="text-body text-muted hover:text-primary">
            <ArrowLeft className="mr-1 inline h-4 w-4" aria-hidden /> Retour aux dépenses
          </Link>
          <h1 className="mt-1 break-words text-page font-semibold leading-tight text-ink">
            {expense.label}
          </h1>
          <div className="mt-1 flex flex-wrap items-center gap-2 text-body text-muted">
            {expense.reference} · {formatDate(expense.expense_date)}
            <Badge variant={STATES[state].variant}>{STATES[state].label}</Badge>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {state === "pending" && can("expense:approve") && (
            <Button size="sm" loading={action.isPending} onClick={() => run({ type: "approve" })}>
              Donner l&apos;accord
            </Button>
          )}
          {state === "due" && canEdit && (
            <Button size="sm" onClick={() => openDialog("settle")}>Régler</Button>
          )}
          {settled && canEdit && (
            <Button
              size="sm"
              variant="outline"
              disabled={action.isPending}
              onClick={() =>
                ask(
                  "Annuler le règlement ?",
                  "La dépense redevient à régler. L'écriture du règlement est annulée, pas effacée.",
                  "Annuler le règlement",
                  { type: "unsettle" },
                )
              }
            >
              Annuler le règlement
            </Button>
          )}
          {canEdit && !settled && (
            <Button size="sm" variant="outline" onClick={() => openDialog("edit")}>Corriger</Button>
          )}
          {canEdit && (
            <Button
              size="sm"
              variant="outline"
              className="text-danger hover:bg-danger-soft"
              onClick={() => openDialog("cancel")}
            >
              Annuler la dépense
            </Button>
          )}
        </div>
      </div>

      {error && !dialog && <Notice tone="danger">{error}</Notice>}
      {expense.account_mismatch && (
        <p className="flex items-start gap-2 text-body text-muted">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-warning" aria-hidden />
          Le compte {expense.charge_account ?? "utilisé"} n&apos;est pas celui de la catégorie
          actuelle. S&apos;il est faux, corrigez la dépense pour refaire l&apos;écriture.
        </p>
      )}

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="min-w-0 space-y-6">
          <Card className="p-5">
            <dl className="grid grid-cols-2 gap-5 sm:grid-cols-3">
              <Info label="Montant">
                {formatCurrency(expense.amount)}
                {expense.tax_amount > 0 && (
                  <span className="block text-small font-normal text-muted">
                    dont {formatCurrency(expense.tax_amount)} de TVA
                  </span>
                )}
              </Info>
              <Info label="Catégorie">{expense.category}</Info>
              <Info label="Compte de charge">{expense.charge_account ?? "—"}</Info>
              <Info label="Paiement">
                {methodLabel(expense.payment_method)}
                {settled && ` le ${formatDate(expense.paid_on)}`}
              </Info>
              <Info label="Compte payeur">{expense.treasury_account ?? "—"}</Info>
              <Info label="Fournisseur">{expense.supplier_name ?? "—"}</Info>
              <Info label="N° de facture ou de reçu">{expense.piece_number ?? "—"}</Info>
              {expense.notes && <Info label="Notes">{expense.notes}</Info>}
            </dl>
            <div className="mt-5 flex flex-wrap items-center gap-2 border-t border-line pt-4">
              <Paperclip className="h-4 w-4 text-faint" aria-hidden />
              {expense.attachment_name ? (
                <button
                  type="button"
                  className="min-w-0 break-all text-left text-body text-primary underline"
                  onClick={() => {
                    setError(null);
                    openAttachment(expense.id).catch(() =>
                      setError("Le justificatif n'a pas pu être ouvert."),
                    );
                  }}
                >
                  {expense.attachment_name}
                </button>
              ) : (
                <span className="text-body text-muted">Aucun justificatif</span>
              )}
              {can("expense:create") && state !== "cancelled" && (
                <>
                  <input
                    ref={fileInput}
                    type="file"
                    className="hidden"
                    accept="application/pdf,image/jpeg,image/png,image/webp"
                    aria-label="Justificatif"
                    onChange={(event) => {
                      const file = event.target.files?.[0];
                      event.target.value = "";
                      if (file) void run({ type: "attach", file });
                    }}
                  />
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={action.isPending}
                    onClick={() => fileInput.current?.click()}
                  >
                    {expense.attachment_name ? "Remplacer" : "Joindre un fichier"}
                  </Button>
                </>
              )}
              {expense.attachment_name && canEdit && (
                <Button
                  size="sm"
                  variant="outline"
                  disabled={action.isPending}
                  onClick={() =>
                    ask(
                      "Retirer le justificatif ?",
                      "Le fichier est supprimé et ne pourra pas être récupéré.",
                      "Retirer",
                      { type: "detach" },
                    )
                  }
                >
                  Retirer
                </Button>
              )}
            </div>
          </Card>

          <Card className="space-y-5 p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-title font-semibold text-ink">Écritures comptables</h2>
              {can("journal_entry:view") && entries.length > 0 && (
                <Link
                  href="/dashboard/accounting/entries"
                  className="text-body text-primary underline"
                >
                  Voir le journal
                </Link>
              )}
            </div>
            {entries.length === 0 ? (
              <p className="text-body text-muted">
                {state === "pending"
                  ? "L'écriture sera créée après l'accord d'un responsable."
                  : "Aucune écriture."}
              </p>
            ) : (
              entries.map((entry) => (
                <div key={entry.reference}>
                  <p className="text-body font-medium text-ink">
                    {entry.reference} · {formatDate(entry.entry_date)} · journal {entry.journal_code}
                  </p>
                  <p className="text-small text-muted">{entry.description}</p>
                  <EntryLines lines={entry.lines} caption={`Écriture ${entry.reference}`} />
                </div>
              ))
            )}
          </Card>
        </div>
        <DocumentHistoryPanel
          kind="expense"
          id={expense.id}
          version={dataUpdatedAt}
          className="max-h-[32rem] xl:sticky xl:top-6 xl:max-h-[calc(100dvh-8rem)] xl:self-start"
        />
      </div>

      <ExpenseForm
        open={dialog === "edit"}
        onOpenChange={(open) => !open && setDialog(null)}
        expense={expense}
        onSaved={(_saved, warning) => setError(warning)}
      />
      <FormDialog
        open={dialog === "settle"}
        onOpenChange={(open) => !open && setDialog(null)}
        title="Régler la dépense"
        description={`${formatCurrency(expense.amount)} à ${expense.supplier_name ?? "ce fournisseur"}`}
        size="sm"
        error={error}
        pending={action.isPending}
        submitLabel="Enregistrer le règlement"
        onSubmit={() =>
          run({
            type: "settle",
            data: {
              payment_method: payment.method,
              treasury_account_id: payment.accountId,
              paid_on: paidOn || today(),
            },
          })
        }
      >
        <TreasuryFields value={payment} onChange={setPayment} options={options} />
        <Field label="Date du règlement" required>
          {({ id: field }) => (
            <Input
              id={field}
              type="date"
              value={paidOn}
              min={expense.expense_date ?? undefined}
              onChange={(event) => setPaidOn(event.target.value)}
            />
          )}
        </Field>
      </FormDialog>
      <FormDialog
        open={dialog === "cancel"}
        onOpenChange={(open) => !open && setDialog(null)}
        title={`Annuler ${expense.reference} ?`}
        description={
          state === "pending"
            ? "La dépense reste visible, avec l'état « Annulée »."
            : "Une écriture contraire l'annule en comptabilité. Rien n'est effacé, et l'annulation est définitive."
        }
        size="sm"
        error={error}
        pending={action.isPending}
        submitLabel="Annuler la dépense"
        onSubmit={() => run({ type: "cancel", reason })}
      >
        <Field label="Motif">
          {({ id: field }) => (
            <Input
              id={field}
              value={reason}
              maxLength={300}
              placeholder="Ex. : saisie en double"
              onChange={(event) => setReason(event.target.value)}
            />
          )}
        </Field>
      </FormDialog>
    </div>
  );
}
