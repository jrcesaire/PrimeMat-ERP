/**
 * Préremplissage de l'encaissement depuis une facture (lot L2).
 *
 * L'écran « Encaisser » existait déjà dans le module Paiements ; ce module
 * ajoute seulement la possibilité de l'ouvrir **directement sur une facture**
 * via `/dashboard/payments/new?invoice=123`, avec le reste dû prérempli.
 *
 * Toutes les fonctions sont pures : la logique est testable sans DOM et sans
 * appel réseau, la page ne fait que brancher l'état React dessus.
 */

/** Champs de facture utiles au préremplissage (sous-ensemble de `Invoice`). */
export interface PrefillInvoice {
  id: number;
  reference: string;
  status: string;
  amount_total: number;
  paid_amount: number;
}

/** Valeurs initiales du formulaire d'encaissement. */
export interface PaymentDefaults {
  invoiceId: number | null;
  amount: number;
  method: string;
  error: string | null;
}

/** Moyen de paiement proposé par défaut. */
export const DEFAULT_PAYMENT_METHOD = "cash";

/** Statuts pour lesquels une facture ne peut pas être encaissée. */
const NON_PAYABLE_STATUSES: Record<string, string> = {
  draft: "Cette facture est en brouillon : confirmez-la avant de l'encaisser.",
  cancelled: "Cette facture est annulée : elle ne peut pas être encaissée.",
};

/** Arrondit au centime (évite les artefacts de virgule flottante). */
function roundCents(value: number): number {
  return Math.round(value * 100) / 100;
}

/** Reste dû d'une facture, jamais négatif, arrondi au centime. */
export function remainingDue(invoice: PrefillInvoice): number {
  return Math.max(0, roundCents(invoice.amount_total - invoice.paid_amount));
}

/**
 * Motif pour lequel la facture n'est pas encaissable, ou `null` si elle l'est.
 */
export function unpayableReason(invoice: PrefillInvoice): string | null {
  const byStatus = NON_PAYABLE_STATUSES[invoice.status];
  if (byStatus) return byStatus;
  if (remainingDue(invoice) <= 0) {
    return "Cette facture est déjà soldée : il n'y a rien à encaisser.";
  }
  return null;
}

/**
 * Construit les valeurs initiales du formulaire à partir du paramètre d'URL.
 *
 * - paramètre absent ou vide → formulaire vierge, sans erreur ;
 * - identifiant inconnu → erreur explicite (la facture a pu être supprimée) ;
 * - facture non encaissable → `invoiceId` conservé pour l'affichage, `amount`
 *   à 0 et `error` renseigné ;
 * - facture valide → `amount` = reste dû.
 */
export function buildPaymentDefaults(
  invoices: readonly PrefillInvoice[],
  rawInvoiceId: string | number | null | undefined,
): PaymentDefaults {
  const empty: PaymentDefaults = {
    invoiceId: null,
    amount: 0,
    method: DEFAULT_PAYMENT_METHOD,
    error: null,
  };

  if (rawInvoiceId === null || rawInvoiceId === undefined || rawInvoiceId === "") {
    return empty;
  }

  const invoiceId = Number(rawInvoiceId);
  if (!Number.isInteger(invoiceId) || invoiceId <= 0) {
    return { ...empty, error: "Identifiant de facture invalide." };
  }

  const invoice = invoices.find((item) => item.id === invoiceId);
  if (!invoice) {
    return { ...empty, error: "Facture introuvable : elle a peut-être été supprimée." };
  }

  const reason = unpayableReason(invoice);
  if (reason) {
    return { ...empty, invoiceId, error: reason };
  }

  return {
    invoiceId,
    amount: remainingDue(invoice),
    method: DEFAULT_PAYMENT_METHOD,
    error: null,
  };
}

/** Lien vers l'encaissement d'une facture donnée. */
export function paymentLinkForInvoice(invoiceId: number): string {
  return `/dashboard/payments/new?invoice=${invoiceId}`;
}
