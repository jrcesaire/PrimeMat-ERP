/**
 * Détail d'une dépense — lecture.
 */
"use client";
import { RowsSkeleton } from "@/components/ui/skeleton";

import { use } from "react";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { Card } from "@/components/ui/card";
import { useExpenses, type Expense } from "@/hooks/useOperations";
import { formatCurrency, formatDate } from "@/lib/utils";

const CATEGORY_LABELS: Record<string, string> = {
  general: "Général",
  transport: "Transport",
  salaires: "Salaires",
  loyer: "Loyer",
  utilities: "Eau / Électricité",
  achats: "Achats",
};

const METHOD_LABELS: Record<string, string> = {
  cash: "Espèces",
  mobile_money: "Mobile Money",
  bank: "Virement",
};

export default function ExpenseDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id: idParam } = use(params);
  const id = Number(idParam) || 0;
  const { data: expenses = [], isLoading } = useExpenses();

  const expense: Expense | undefined = expenses.find((e) => e.id === id);
  if (isLoading)
    return <RowsSkeleton />;
  if (!expense)
    return (
      <p className="p-6 text-body text-muted">
        Dépense introuvable (ou accès refusé).
      </p>
    );

  return (
    <div className="space-y-8">
      <div>
        <Link href="/dashboard/expenses" className="text-body text-muted hover:text-primary">
          <ArrowLeft className="mr-1 inline h-4 w-4" /> Retour aux dépenses
        </Link>
        <h1 className="mt-1 text-page font-semibold leading-tight text-ink">
          {expense.reference} — {expense.label}
        </h1>
        <p className="text-body text-muted">
          {expense.expense_date ? formatDate(expense.expense_date) : "Date inconnue"}
        </p>
      </div>

      <Card className="grid grid-cols-2 gap-6 p-4 sm:grid-cols-4">
        <div>
          <p className="text-small text-muted">Catégorie</p>
          <p className="text-body font-medium text-ink">
            {CATEGORY_LABELS[expense.category] ?? expense.category}
          </p>
        </div>
        <div>
          <p className="text-small text-muted">Mode de paiement</p>
          <p className="text-body font-medium text-ink">
            {METHOD_LABELS[expense.payment_method] ?? expense.payment_method}
          </p>
        </div>
        <div>
          <p className="text-small text-muted">Montant</p>
          <p className="text-title font-bold text-danger">
            -{formatCurrency(expense.amount)}
          </p>
        </div>
      </Card>

      {expense.notes && (
        <Card className="p-4">
          <p className="text-small text-muted">Notes</p>
          <p className="mt-1 text-body text-muted">{expense.notes}</p>
        </Card>
      )}
    </div>
  );
}