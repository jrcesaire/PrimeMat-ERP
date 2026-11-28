/**
 * Adresse d'un client — texte prêt à imprimer ou à préremplir.
 *
 * Convention unique (écran de devis, facture, PDF) : première adresse
 * structurée du client, composée de `line_1` et de la ville. Renvoie une
 * chaîne vide quand le client n'a aucune adresse — le champ reste alors
 * librement saisissable.
 */
import type { Partner } from "./types";

export function partnerBillingAddress(
  partner: Partner | null | undefined,
): string {
  const first = partner?.addresses?.[0];
  return [first?.line_1, first?.city]
    .map((part) => (part ?? "").trim())
    .filter(Boolean)
    .join(", ");
}
