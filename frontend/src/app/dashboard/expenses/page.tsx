/**
 * Dépenses — liste, filtres et totaux par catégorie et par compte.
 */
"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { AlertTriangle, Paperclip } from "lucide-react";

import { ExpenseForm } from "@/components/expenses/expense-form";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Notice } from "@/components/ui/notice";
import { PageHeader } from "@/components/ui/page-header";
import { Select } from "@/components/ui/select";
import { RowsSkeleton } from "@/components/ui/skeleton";
import { usePermission } from "@/hooks/useAuth";
import { useExpenses } from "@/hooks/useExpenses";
import { useNewForm } from "@/hooks/useNewForm";
import {
  expenseState,
  expenseTotals,
  filterExpenses,
  methodLabel,
  NO_FILTER,
  STATES,
  type ExpenseFilters,
} from "@/lib/expenses";
import { formatCurrency, formatDate } from "@/lib/utils";

const HEAD = "px-4 py-3 text-micro font-semibold uppercase tracking-[0.06em] text-muted";

interface Message {
  tone: "success" | "danger";
  text: string;
}

/** Résultat d'une saisie faite à `/new` : la liste qui suit est une autre page. */
let carried: Message | null = null;

export default function ExpensesPage() {
  const router = useRouter();
  const form = useNewForm("/dashboard/expenses");
  const can = usePermission();
  const { data: expenses = [], isLoading, error } = useExpenses();
  const [filters, setFilters] = useState<ExpenseFilters>(NO_FILTER);
  const [message, setMessage] = useState<Message | null>(() => carried);
  useEffect(() => {
    carried = null;
  }, []);
  const set = (changes: Partial<ExpenseFilters>) =>
    setFilters((current) => ({ ...current, ...changes }));

  const shown = useMemo(() => filterExpenses(expenses, filters), [expenses, filters]);
  const totals = useMemo(() => expenseTotals(shown), [shown]);
  const categories = useMemo(
    () => [...new Set(expenses.map((expense) => expense.category))].sort((a, b) => a.localeCompare(b, "fr")),
    [expenses],
  );
  const mismatches = expenses.filter((expense) => expense.account_mismatch).length;
  const filtered = Object.values(filters).some(Boolean);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Dépenses"
        subtitle={`${formatCurrency(totals.total)} comptabilisés${filtered ? " dans cette sélection" : ""}`}
        actions={
          can("expense:create") && (
            <Button
              onClick={() => {
                setMessage(null);
                form.onOpenChange(true);
              }}
            >
              Nouvelle dépense
            </Button>
          )
        }
      />

      <ExpenseForm
        open={form.open}
        onOpenChange={form.onOpenChange}
        routed={form.routed}
        onSaved={(expense, warning) => {
          const result: Message = warning
            ? { tone: "danger", text: warning }
            : {
                tone: "success",
                text:
                  expense.status === "pending"
                    ? `${expense.reference} attend l'accord d'un responsable.`
                    : `${expense.reference} est enregistrée et comptabilisée.`,
              };
          if (form.routed) carried = result;
          setMessage(result);
        }}
      />

      {message && <Notice tone={message.tone}>{message.text}</Notice>}
      {error && <Notice tone="danger">Les dépenses n&apos;ont pas pu être chargées.</Notice>}
      {mismatches > 0 && filters.state !== "mismatch" && (
        <p className="flex flex-wrap items-center gap-2 text-body text-muted">
          <AlertTriangle className="h-4 w-4 shrink-0 text-warning" aria-hidden />
          {mismatches === 1
            ? "1 dépense utilise un autre compte que celui de sa catégorie."
            : `${mismatches} dépenses utilisent un autre compte que celui de leur catégorie.`}
          <button
            type="button"
            className="text-primary underline"
            onClick={() => setFilters({ ...NO_FILTER, state: "mismatch" })}
          >
            Les afficher
          </button>
        </p>
      )}

      <Card className="grid grid-cols-1 gap-4 p-4 sm:grid-cols-2 xl:grid-cols-5">
        <Field label="Recherche">
          {({ id }) => (
            <Input
              id={id}
              type="search"
              value={filters.search}
              placeholder="Libellé, fournisseur, compte…"
              onChange={(event) => set({ search: event.target.value })}
            />
          )}
        </Field>
        <Field label="Du">
          {({ id }) => (
            <Input
              id={id}
              type="date"
              value={filters.from}
              onChange={(event) => set({ from: event.target.value })}
            />
          )}
        </Field>
        <Field label="Au">
          {({ id }) => (
            <Input
              id={id}
              type="date"
              value={filters.to}
              onChange={(event) => set({ to: event.target.value })}
            />
          )}
        </Field>
        <Field label="Catégorie">
          {({ id }) => (
            <Select
              id={id}
              value={filters.category}
              onChange={(event) => set({ category: event.target.value })}
            >
              <option value="">Toutes</option>
              {categories.map((category) => (
                <option key={category} value={category}>{category}</option>
              ))}
            </Select>
          )}
        </Field>
        <Field label="État">
          {({ id }) => (
            <Select
              id={id}
              value={filters.state}
              onChange={(event) => set({ state: event.target.value as ExpenseFilters["state"] })}
            >
              <option value="">Tous</option>
              {Object.entries(STATES).map(([state, { label }]) => (
                <option key={state} value={state}>{label}</option>
              ))}
              <option value="mismatch">Compte à vérifier</option>
            </Select>
          )}
        </Field>
      </Card>

      {totals.rows.length > 0 && (
        <Card className="p-0">
          <details>
            <summary className="cursor-pointer px-4 py-3 text-body font-medium text-ink">
              Totaux par catégorie et par compte
              {totals.due > 0 && (
                <span className="font-normal text-muted"> · {formatCurrency(totals.due)} à régler</span>
              )}
              {totals.pending > 0 && (
                <span className="font-normal text-muted">
                  {" "}· {formatCurrency(totals.pending)} en attente d&apos;accord
                </span>
              )}
            </summary>
            <div
              className="overflow-x-auto border-t border-line"
              role="region"
              aria-label="Totaux par catégorie et par compte"
              tabIndex={0}
            >
              <table className="w-full text-body">
                <thead>
                  <tr className="border-b border-line text-left">
                    <th scope="col" className={HEAD}>Catégorie</th>
                    <th scope="col" className={HEAD}>Compte</th>
                    <th scope="col" className={`${HEAD} text-right`}>Dépenses</th>
                    <th scope="col" className={`${HEAD} text-right`}>Total</th>
                  </tr>
                </thead>
                <tbody>
                  {totals.rows.map((row) => (
                    <tr key={`${row.category}${row.account}`} className="border-b border-line last:border-0">
                      <td className="px-4 py-2 text-ink">{row.category}</td>
                      <td className="px-4 py-2 tabular-nums text-muted">{row.account}</td>
                      <td className="px-4 py-2 text-right tabular-nums text-muted">{row.count}</td>
                      <td className="whitespace-nowrap px-4 py-2 text-right font-medium tabular-nums text-ink">
                        {formatCurrency(row.amount)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </Card>
      )}

      <Card className="overflow-x-auto p-0">
        {isLoading ? (
          <RowsSkeleton />
        ) : shown.length === 0 ? (
          <div className="p-10 text-center text-body text-muted">
            <p>{filtered ? "Aucune dépense ne correspond à ces filtres." : "Aucune dépense."}</p>
            {filtered && (
              <Button variant="outline" className="mt-4" onClick={() => setFilters(NO_FILTER)}>
                Effacer les filtres
              </Button>
            )}
          </div>
        ) : (
          <table className="w-full text-body">
            <thead>
              <tr className="border-b border-line text-left">
                <th scope="col" className={HEAD}>Référence</th>
                <th scope="col" className={HEAD}>Date</th>
                <th scope="col" className={HEAD}>Libellé</th>
                <th scope="col" className={HEAD}>Catégorie</th>
                <th scope="col" className={HEAD}>Paiement</th>
                <th scope="col" className={HEAD}>État</th>
                <th scope="col" className={`${HEAD} text-right`}>Montant</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((expense) => {
                const state = STATES[expenseState(expense)];
                return (
                  <tr
                    key={expense.id}
                    onClick={() => router.push(`/dashboard/expenses/${expense.id}`)}
                    className="cursor-pointer border-b border-line last:border-0 hover:bg-subtle"
                  >
                    <td className="whitespace-nowrap px-4 py-3">
                      <Link
                        href={`/dashboard/expenses/${expense.id}`}
                        onClick={(event) => event.stopPropagation()}
                        className="font-medium text-ink hover:text-primary hover:underline"
                      >
                        {expense.reference}
                      </Link>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-muted">
                      {formatDate(expense.expense_date)}
                    </td>
                    <td className="min-w-[12rem] px-4 py-3 text-ink">
                      {expense.label}
                      {expense.attachment_name && (
                        <Paperclip
                          className="ml-1.5 inline h-3.5 w-3.5 text-faint"
                          aria-label="Justificatif joint"
                        />
                      )}
                      {expense.supplier_name && (
                        <span className="block text-small text-muted">{expense.supplier_name}</span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <span className="text-ink">{expense.category}</span>
                      <span className="block text-small tabular-nums text-muted">
                        {expense.charge_account ?? "Sans compte"}
                        {expense.account_mismatch && (
                          <AlertTriangle
                            className="ml-1 inline h-3.5 w-3.5 text-warning"
                            aria-label="Compte différent de celui de la catégorie"
                          />
                        )}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-muted">{methodLabel(expense.payment_method)}</td>
                    <td className="px-4 py-3">
                      <Badge variant={state.variant} className="whitespace-nowrap">{state.label}</Badge>
                    </td>
                    <td
                      className={`whitespace-nowrap px-4 py-3 text-right font-semibold tabular-nums ${
                        expense.status === "cancelled" ? "text-muted line-through" : "text-ink"
                      }`}
                    >
                      {formatCurrency(expense.amount)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </Card>
    </div>
  );
}
