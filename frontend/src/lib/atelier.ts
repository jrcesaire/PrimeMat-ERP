/**
 * Calculs de l'affichage « Atelier » — fonctions pures, testées sans rendu.
 */

/** Marge d'une pastille, largeur moyenne d'un caractère, écart et « Plus » (px). */
const ENTRY_PADDING = 32;
const CHAR_WIDTH = 8;
const ENTRY_GAP = 4;
const MORE_WIDTH = 144;

/**
 * Nombre d'entrées, bouton « Plus » compris, qui tiennent dans la largeur.
 *
 * La largeur des libellés est estimée par excès : mieux vaut un module de trop
 * dans « Plus » qu'une pastille coupée.
 */
export function navCapacity(labels: string[], width: number): number {
  let used = MORE_WIDTH;
  let count = 0;
  for (const label of labels) {
    used += label.length * CHAR_WIDTH + ENTRY_PADDING + ENTRY_GAP;
    if (used > width) break;
    count += 1;
  }
  return count + 1;
}

const plural = (count: number, one: string, many: string) =>
  `${count.toLocaleString("fr-FR")} ${count > 1 ? many : one}`;

/** Résumé du jour, en une phrase, sous la salutation. */
export function daySummary(counts: {
  requests: number;
  openInvoices: number;
  draftOrders: number;
}): string {
  const parts = [
    counts.requests > 0 &&
      plural(counts.requests, "demande de devis à traiter", "demandes de devis à traiter"),
    counts.openInvoices > 0 &&
      plural(counts.openInvoices, "facture à encaisser", "factures à encaisser"),
    counts.draftOrders > 0 &&
      plural(counts.draftOrders, "commande en brouillon", "commandes en brouillon"),
  ].filter((part): part is string => Boolean(part));

  if (parts.length === 0) return "Rien en attente : tout est à jour.";
  if (parts.length === 1) return `${parts[0]}.`;
  return `${parts.slice(0, -1).join(", ")} et ${parts[parts.length - 1]}.`;
}

/** « 2026-09 » → « sept. » (ou « septembre ») ; tout autre texte est rendu tel quel. */
export function monthName(month: string, style: "short" | "long" = "short"): string {
  const match = /^(\d{4})-(\d{2})$/.exec(month);
  if (!match) return month;
  return new Date(Number(match[1]), Number(match[2]) - 1, 1).toLocaleDateString("fr-FR", {
    month: style,
  });
}

/**
 * Écart entre les deux derniers mois **terminés**, en pourcentage arrondi.
 *
 * La dernière valeur est le mois en cours : le comparer à un mois plein
 * afficherait une chute à chaque début de mois. `null` sans mois de comparaison.
 */
export function monthDelta(values: number[]): number | null {
  const previous = values[values.length - 3] ?? 0;
  const current = values[values.length - 2] ?? 0;
  if (previous <= 0) return null;
  return Math.round(((current - previous) / previous) * 100);
}

/** Tracé SVG d'une mini-courbe ; vide si la série ne varie pas (rien à montrer). */
export function sparkPath(values: number[], width: number, height: number): string {
  const max = Math.max(...values);
  const min = Math.min(...values);
  const range = max - min;
  if (values.length < 2 || range === 0) return "";
  const step = width / (values.length - 1);
  return values
    .map((value, index) => {
      const x = Math.round(index * step * 10) / 10;
      const y = Math.round((height - ((value - min) / range) * height) * 10) / 10;
      return `${index === 0 ? "M" : "L"}${x} ${y}`;
    })
    .join(" ");
}
