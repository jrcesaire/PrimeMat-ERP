/**
 * Page Dépenses — liste et enregistrement rapide.
 */
"use client";
import { NumberInput } from "@/components/ui/number-input";
import { RowsSkeleton } from "@/components/ui/skeleton";

import { useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useExpenses, useCreateExpense } from "@/hooks/useOperations";
import { ViewSwitcher } from "@/components/shared/view-switcher";
import { cn, formatCurrency, formatDate, lastRouteSegment } from "@/lib/utils";

/** Vue du module Dépenses (sous-routes « Nouvelle dépense » / « Journal »). */
export type ExpensesView = "new" | "list";

/** Sous-route → vue : /dashboard/expenses/new ouvre la saisie. */
function viewFromPath(pathname: string | null): ExpensesView {
  return lastRouteSegment(pathname) === "new" ? "new" : "list";
}

export default function ExpensesPage() {
  const router = useRouter();
  const pathname = usePathname();
  const { data: expenses = [], isLoading } = useExpenses();
  const createExpense = useCreateExpense();

  const [label, setLabel] = useState("");
  const [category, setCategory] = useState("general");
  const [amount, setAmount] = useState(0);
  const [method, setMethod] = useState("cash");
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<ExpensesView>(viewFromPath(pathname));

  const total = expenses.reduce((s, e) => s + (e.amount || 0), 0);

  const handleCreate = async () => {
    setError(null);
    if (!label.trim()) return setError("Libellé requis.");
    if (amount <= 0) return setError("Montant requis.");
    try {
      await createExpense.mutateAsync({
        label: label.trim(),
        category,
        amount,
        payment_method: method,
      });
      setLabel("");
      setAmount(0);
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setError(typeof detail === "string" ? detail : "Erreur lors de l'enregistrement");
    }
  };

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-page font-semibold leading-tight text-ink">Dépenses</h1>
        <p className="text-body text-muted">
          Total enregistré : <strong>{formatCurrency(total)}</strong>
        </p>
      </div>

      <ViewSwitcher
        value={view}
        onChange={setView}
        options={[
          { key: "new", label: "Nouvelle dépense" },
          { key: "list", label: "Journal de dépenses" },
        ]}
      />

      {/* Saisie rapide */}
      <Card className={cn("space-y-3 p-4", view !== "new" && "hidden")}>
        <h2 className="font-semibold text-ink">Enregistrer une dépense</h2>
        {error && <div className="rounded-control bg-danger-soft p-3 text-body text-danger">{error}</div>}
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-5">
          <Input aria-label="Libellé (ex : Carburant)"
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            placeholder="Libellé (ex : Carburant)"
            className="sm:col-span-2"
          />
          <select aria-label="Catégorie de dépense"
            className="rounded-control border border-line px-3 py-2 text-body"
            value={category}
            onChange={(e) => setCategory(e.target.value)}
          >
            <option value="general">Général</option>
            <option value="transport">Transport</option>
            <option value="salaires">Salaires</option>
            <option value="loyer">Loyer</option>
            <option value="utilities">Eau / Électricité</option>
            <option value="achats">Achats</option>
          </select>
          <select aria-label="Mode de paiement"
            className="rounded-control border border-line px-3 py-2 text-body"
            value={method}
            onChange={(e) => setMethod(e.target.value)}
          >
            <option value="cash">Espèces</option>
            <option value="mobile_money">Mobile Money</option>
            <option value="bank">Virement</option>
          </select>
          <NumberInput aria-label="Montant"
            min={0}
            value={amount || ""}
            onChange={(v) => setAmount(v)}
            placeholder="Montant"
          />
        </div>
        <Button onClick={handleCreate} disabled={createExpense.isPending}>
          {createExpense.isPending ? "Enregistrement…" : "Enregistrer la dépense"}
        </Button>
      </Card>

      {/* Liste */}
      <Card className={cn("overflow-hidden p-0", view !== "list" && "hidden")}>
        {isLoading ? (
          <RowsSkeleton />
        ) : expenses.length === 0 ? (
          <p className="p-10 text-center text-body text-muted">Aucune dépense.</p>
        ) : (
          <table className="w-full text-body">
            <thead>
              <tr className="border-b border-line text-left text-micro uppercase tracking-[0.06em] text-muted">
                <th className="px-4 py-3">Référence</th>
                <th className="px-4 py-3">Date</th>
                <th className="px-4 py-3">Libellé</th>
                <th className="px-4 py-3">Catégorie</th>
                <th className="px-4 py-3">Mode</th>
                <th className="px-4 py-3 text-right">Montant</th>
              </tr>
            </thead>
            <tbody>
              {expenses.map((e) => (
                <tr
                  key={e.id}
                  onClick={() => router.push(`/dashboard/expenses/${e.id}`)}
                  className="cursor-pointer border-b border-line hover:bg-subtle"
                >
                  <td className="px-4 py-3 font-medium text-ink hover:text-primary hover:underline">{e.reference}</td>
                  <td className="px-4 py-3 text-muted">
                    {e.expense_date ? formatDate(e.expense_date) : "—"}
                  </td>
                  <td className="px-4 py-3">{e.label}</td>
                  <td className="px-4 py-3">
                    <span className="inline-flex rounded-full bg-subtle px-2.5 py-0.5 text-small font-medium text-muted">
                      {e.category}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-muted">{e.payment_method}</td>
                  <td className="px-4 py-3 text-right font-semibold text-danger">
                    -{formatCurrency(e.amount)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </div>
  );
}
