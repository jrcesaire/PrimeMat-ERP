/**
 * Dépenses : types, libellés, contrôle de la saisie, filtres et totaux.
 */
export type ExpenseStatus = "pending" | "posted" | "cancelled";

export interface Expense {
  id: number;
  reference: string;
  label: string;
  status: ExpenseStatus;
  category: string;
  category_id: number | null;
  /** Compte retenu à la saisie : il ne suit pas les changements de catégorie. */
  charge_account: string | null;
  amount: number;
  tax_amount: number;
  expense_date: string | null;
  payment_method: string;
  on_credit: boolean;
  paid_on: string | null;
  treasury_account: string | null;
  supplier_id: number | null;
  supplier_name: string | null;
  piece_number: string | null;
  notes: string | null;
  attachment_name: string | null;
  /** Compte différent de celui de la catégorie. */
  account_mismatch: boolean;
}

export interface ExpenseCategory {
  id: number;
  name: string;
  group_name: string;
  account_code: string;
  account_name: string | null;
  is_active: boolean;
  usage: number;
}

export interface EntryLine {
  account_code: string;
  account_name: string | null;
  label: string | null;
  debit: number;
  credit: number;
}

export interface ExpenseEntry {
  reference: string;
  entry_date: string;
  journal_code: string;
  description: string | null;
  lines: EntryLine[];
}

export interface TreasuryChoice {
  id: number;
  name: string;
  account_code: string;
  kind: string;
}

export interface ExpenseOptions {
  vat_allowed: boolean;
  treasury_accounts: TreasuryChoice[];
  default_accounts: Record<string, string>;
  approval_threshold: number | null;
  can_approve: boolean;
}

export interface ExpensePayload {
  label: string;
  category_id: number;
  amount: number;
  tax_amount: number;
  expense_date: string;
  payment_method: string;
  treasury_account_id: number | null;
  supplier_id: number | null;
  piece_number: string | null;
  notes: string | null;
}

export const PAYMENT_METHODS: Record<string, string> = {
  cash: "Espèces",
  bank: "Virement",
  check: "Chèque",
  mobile_money: "Mobile Money",
};
export const CREDIT = "credit";

export function methodLabel(method: string): string {
  return method === CREDIT ? "À payer plus tard" : (PAYMENT_METHODS[method] ?? method);
}

/** Comptes de trésorerie utilisables avec un mode de paiement. */
export function treasuryFor(options: ExpenseOptions | undefined, method: string): TreasuryChoice[] {
  const kind = method === "check" ? "bank" : method;
  return options?.treasury_accounts.filter((account) => account.kind === kind) ?? [];
}

export type ExpenseState = "pending" | "due" | "paid" | "cancelled";

export const STATES: Record<
  ExpenseState,
  { label: string; variant: "warning" | "info" | "success" | "neutral" }
> = {
  pending: { label: "En attente d'accord", variant: "warning" },
  due: { label: "À régler", variant: "info" },
  paid: { label: "Payée", variant: "success" },
  cancelled: { label: "Annulée", variant: "neutral" },
};

export function expenseState(
  expense: Pick<Expense, "status" | "on_credit" | "paid_on">,
): ExpenseState {
  if (expense.status === "cancelled" || expense.status === "pending") return expense.status;
  return expense.on_credit && !expense.paid_on ? "due" : "paid";
}

/** Catégories actives, réunies par groupe dans l'ordre de la liste. */
export function groupCategories<T extends Pick<ExpenseCategory, "group_name">>(
  categories: T[],
): [string, T[]][] {
  const groups = new Map<string, T[]>();
  for (const category of categories) {
    groups.set(category.group_name, [...(groups.get(category.group_name) ?? []), category]);
  }
  return [...groups];
}

/** Ce qui manque à une saisie, ou `null` si elle est complète. */
export function expenseError(data: ExpensePayload): string | null {
  if (!data.label) return "Indiquez le libellé de la dépense.";
  if (!data.category_id) return "Choisissez une catégorie.";
  if (!(data.amount > 0)) return "Indiquez le montant.";
  if (data.tax_amount >= data.amount) return "La TVA doit être inférieure au montant total.";
  if (!data.expense_date) return "Indiquez la date.";
  if (data.payment_method === CREDIT && !data.supplier_id) {
    return "Choisissez le fournisseur à payer plus tard.";
  }
  return null;
}

export interface ExpenseFilters {
  search: string;
  from: string;
  to: string;
  category: string;
  state: ExpenseState | "mismatch" | "";
}

export const NO_FILTER: ExpenseFilters = {
  search: "", from: "", to: "", category: "", state: "",
};

const plain = (text: string) =>
  text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

export function filterExpenses(expenses: Expense[], filters: ExpenseFilters): Expense[] {
  const search = plain(filters.search.trim());
  return expenses.filter((expense) => {
    const day = expense.expense_date ?? "";
    if (filters.from && day < filters.from) return false;
    if (filters.to && day > filters.to) return false;
    if (filters.category && expense.category !== filters.category) return false;
    if (filters.state === "mismatch") {
      if (!expense.account_mismatch) return false;
    } else if (filters.state && expenseState(expense) !== filters.state) {
      return false;
    }
    if (!search) return true;
    return [
      expense.reference, expense.label, expense.category, expense.charge_account,
      expense.supplier_name, expense.piece_number,
    ].some((value) => value && plain(value).includes(search));
  });
}

export interface ExpenseTotals {
  /** Dépenses comptabilisées : ni annulées, ni en attente d'accord. */
  total: number;
  due: number;
  pending: number;
  /** Une ligne par catégorie et compte, de la plus forte à la plus faible. */
  rows: { category: string; account: string; amount: number; count: number }[];
}

export function expenseTotals(expenses: Expense[]): ExpenseTotals {
  const totals: ExpenseTotals = { total: 0, due: 0, pending: 0, rows: [] };
  const rows = new Map<string, ExpenseTotals["rows"][number]>();
  for (const expense of expenses) {
    const state = expenseState(expense);
    if (state === "cancelled") continue;
    if (state === "pending") {
      totals.pending += expense.amount;
      continue;
    }
    totals.total += expense.amount;
    if (state === "due") totals.due += expense.amount;
    const account = expense.charge_account ?? "—";
    const key = `${expense.category}|${account}`;
    const row = rows.get(key) ?? { category: expense.category, account, amount: 0, count: 0 };
    row.amount += expense.amount;
    row.count += 1;
    rows.set(key, row);
  }
  totals.rows = [...rows.values()].sort((a, b) => b.amount - a.amount);
  return totals;
}

/** Message d'erreur renvoyé par le serveur. */
export function serverMessage(error: unknown, fallback: string): string {
  const detail = (error as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  return typeof detail === "string" ? detail : fallback;
}
