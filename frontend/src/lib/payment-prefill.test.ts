/**
 * Tests du préremplissage d'encaissement (lot L2).
 */
import {
  buildPaymentDefaults,
  DEFAULT_PAYMENT_METHOD,
  paymentLinkForInvoice,
  remainingDue,
  unpayableReason,
  type PrefillInvoice,
} from "./payment-prefill";

/** Facture confirmée, partiellement payée. */
const partial: PrefillInvoice = {
  id: 42,
  reference: "FAC-000042",
  status: "posted",
  amount_total: 120000,
  paid_amount: 20000,
};

/** Facture soldée. */
const paid: PrefillInvoice = { ...partial, id: 43, paid_amount: 120000 };

/** Facture brouillon. */
const draft: PrefillInvoice = { ...partial, id: 44, status: "draft" };

const invoices = [partial, paid, draft];

describe("remainingDue", () => {
  it("renvoie le reste dû arrondi au centime", () => {
    expect(remainingDue(partial)).toBe(100000);
    expect(remainingDue({ ...partial, amount_total: 1000.1, paid_amount: 0.05 })).toBe(1000.05);
  });

  it("ne descend jamais sous zéro", () => {
    expect(remainingDue({ ...partial, paid_amount: 150000 })).toBe(0);
  });
});

describe("unpayableReason", () => {
  it("refuse une facture brouillon", () => {
    expect(unpayableReason(draft)).toContain("brouillon");
  });

  it("refuse une facture annulée", () => {
    expect(unpayableReason({ ...partial, status: "cancelled" })).toContain("annulée");
  });

  it("refuse une facture soldée", () => {
    expect(unpayableReason(paid)).toContain("soldée");
  });

  it("accepte une facture avec un reste dû", () => {
    expect(unpayableReason(partial)).toBeNull();
  });
});

describe("buildPaymentDefaults", () => {
  it("renvoie un formulaire vierge sans paramètre", () => {
    expect(buildPaymentDefaults(invoices, null)).toEqual({
      invoiceId: null,
      amount: 0,
      method: DEFAULT_PAYMENT_METHOD,
      error: null,
    });
  });

  it("préremplit la facture et le reste dû", () => {
    expect(buildPaymentDefaults(invoices, "42")).toEqual({
      invoiceId: 42,
      amount: 100000,
      method: DEFAULT_PAYMENT_METHOD,
      error: null,
    });
  });

  it("signale un identifiant invalide", () => {
    expect(buildPaymentDefaults(invoices, "abc").error).toContain("invalide");
    expect(buildPaymentDefaults(invoices, "-3").error).toContain("invalide");
  });

  it("signale une facture introuvable", () => {
    expect(buildPaymentDefaults(invoices, "999").error).toContain("introuvable");
  });

  it("explique pourquoi une facture brouillon n'est pas encaissable", () => {
    const defaults = buildPaymentDefaults(invoices, 44);
    expect(defaults.invoiceId).toBe(44);
    expect(defaults.amount).toBe(0);
    expect(defaults.error).toContain("brouillon");
  });
});

describe("paymentLinkForInvoice", () => {
  it("construit le lien d'encaissement", () => {
    expect(paymentLinkForInvoice(42)).toBe("/dashboard/payments/new?invoice=42");
  });
});
