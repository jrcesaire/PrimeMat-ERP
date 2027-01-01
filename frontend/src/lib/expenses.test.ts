import {
  expenseError,
  expenseState,
  expenseTotals,
  filterExpenses,
  groupCategories,
  NO_FILTER,
  treasuryFor,
  type Expense,
  type ExpensePayload,
} from "./expenses";

const expense = (changes: Partial<Expense> = {}): Expense => ({
  id: 1, reference: "DEP-1", label: "Gasoil", status: "posted", category: "Carburant",
  category_id: 1, charge_account: "605300", amount: 1000, tax_amount: 0,
  expense_date: "2027-01-10", payment_method: "cash", on_credit: false, paid_on: "2027-01-10",
  treasury_account: "571000", supplier_id: null, supplier_name: null, piece_number: null,
  notes: null, attachment_name: null, account_mismatch: false, ...changes,
});
const due = { on_credit: true, paid_on: null, payment_method: "credit" };

it("déduit l'état affiché", () => {
  expect(expenseState(expense())).toBe("paid");
  expect(expenseState(expense(due))).toBe("due");
  expect(expenseState(expense({ ...due, status: "pending" }))).toBe("pending");
  expect(expenseState(expense({ ...due, status: "cancelled" }))).toBe("cancelled");
});

it("ne totalise que les dépenses comptabilisées", () => {
  const totals = expenseTotals([
    expense(),
    expense({ amount: 500 }),
    expense({ amount: 4000, category: "Loyer", charge_account: "622200", ...due }),
    expense({ amount: 9000, status: "pending" }),
    expense({ amount: 7000, status: "cancelled" }),
  ]);
  expect(totals).toMatchObject({ total: 5500, due: 4000, pending: 9000 });
  expect(totals.rows).toEqual([
    { category: "Loyer", account: "622200", amount: 4000, count: 1 },
    { category: "Carburant", account: "605300", amount: 1500, count: 2 },
  ]);
});

it("filtre par texte sans accent, dates, état et compte à vérifier", () => {
  const rows = [
    expense({ id: 1, label: "Électricité du dépôt" }),
    expense({ id: 2, expense_date: "2026-12-31", ...due }),
    expense({ id: 3, account_mismatch: true, supplier_name: "Total" }),
  ];
  const ids = (changes: object) =>
    filterExpenses(rows, { ...NO_FILTER, ...changes }).map((row) => row.id);
  expect(ids({})).toEqual([1, 2, 3]);
  expect(ids({ search: " electricite " })).toEqual([1]);
  expect(ids({ search: "total" })).toEqual([3]);
  expect(ids({ from: "2027-01-01" })).toEqual([1, 3]);
  expect(ids({ to: "2026-12-31" })).toEqual([2]);
  expect(ids({ state: "due" })).toEqual([2]);
  expect(ids({ state: "mismatch" })).toEqual([3]);
});

it("signale ce qui manque à la saisie", () => {
  const data: ExpensePayload = {
    label: "Gasoil", category_id: 1, amount: 1000, tax_amount: 0, expense_date: "2027-01-10",
    payment_method: "cash", treasury_account_id: null, supplier_id: null, piece_number: null,
    notes: null,
  };
  expect(expenseError(data)).toBeNull();
  expect(expenseError({ ...data, category_id: 0 })).toMatch("catégorie");
  expect(expenseError({ ...data, amount: 0 })).toMatch("montant");
  expect(expenseError({ ...data, tax_amount: 1000 })).toMatch("TVA");
  expect(expenseError({ ...data, payment_method: "credit" })).toMatch("fournisseur");
  expect(expenseError({ ...data, payment_method: "credit", supplier_id: 3 })).toBeNull();
});

it("propose les comptes du mode de paiement, banque comprise pour un chèque", () => {
  const options = {
    vat_allowed: false, default_accounts: {}, approval_threshold: null, can_approve: true,
    treasury_accounts: [
      { id: 1, name: "Caisse", account_code: "571000", kind: "cash" },
      { id: 2, name: "Banque", account_code: "521000", kind: "bank" },
    ],
  };
  expect(treasuryFor(options, "check").map((row) => row.id)).toEqual([2]);
  expect(treasuryFor(options, "mobile_money")).toEqual([]);
  expect(treasuryFor(undefined, "cash")).toEqual([]);
});

it("réunit les catégories d'un même groupe", () => {
  const rows = ["A", "B", "A"].map((group_name, id) => ({ group_name, id }));
  expect(groupCategories(rows).map(([group, list]) => [group, list.length])).toEqual([
    ["A", 2], ["B", 1],
  ]);
});
