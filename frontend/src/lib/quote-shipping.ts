/**
 * Expédition d'un devis — logique pure partagée par l'écran de devis.
 *
 * Deux états, alignés sur le backend (`Quote.shipping_included`) :
 * - « Incluse » : port offert → le montant est forcé à 0 et n'entre pas dans
 *   le total ;
 * - « Non incluse » : le montant saisi est ajouté au total, après la remise
 *   globale et hors assiette de TVA.
 */
export interface ShippingChoice {
  included: boolean;
  /** Montant effectif : toujours 0 quand l'expédition est incluse. */
  amount: number;
}

/** Montant effectif de l'expédition (0 si incluse ou si la saisie est vide). */
export function resolveShipping(
  included: boolean,
  amount: number | string | null | undefined,
): ShippingChoice {
  const parsed = Number(amount);
  const valid = Number.isFinite(parsed) && parsed > 0 ? parsed : 0;
  return { included, amount: included ? 0 : valid };
}

/**
 * Libellé du bouton « Expédition » de la barre des totaux.
 * - « Incluse » quand le port est offert ;
 * - le montant formaté quand il est renseigné ;
 * - « — » tant qu'aucun montant n'est saisi.
 */
export function shippingSummary(
  included: boolean,
  amount: number | string | null | undefined,
  formatCurrency: (value: number) => string,
): string {
  const resolved = resolveShipping(included, amount);
  if (resolved.included) return "Incluse";
  return resolved.amount > 0 ? formatCurrency(resolved.amount) : "—";
}
