/**
 * Mise en forme des nombres et des dates.
 *
 * Règle du plan (§7.7) : **jamais de format en dur**. Tout passe par `Intl`,
 * avec la locale `fr-FR`, pour que les séparateurs de milliers, les dates et
 * les pourcentages restent corrects sans intervention.
 *
 * Ce fichier est volontairement de la logique pure : il est testé (Jest) sans
 * navigateur ni horloge réelle (l'instant courant est toujours un paramètre).
 */

const COUNT_FORMAT = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 0 });
const DATE_FORMAT = new Intl.DateTimeFormat("fr-FR", {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
});
const DATE_TIME_FORMAT = new Intl.DateTimeFormat("fr-FR", {
  dateStyle: "short",
  timeStyle: "short",
});

/** Nombre entier avec séparateur de milliers (`1 234`). */
export function formatCount(value: number): string {
  return COUNT_FORMAT.format(Number.isFinite(value) ? value : 0);
}

/** Date seule (`04/12/2026`). */
export function formatDate(iso: string | Date): string {
  const date = iso instanceof Date ? iso : new Date(iso);
  return Number.isNaN(date.getTime()) ? "—" : DATE_FORMAT.format(date);
}

/** Date et heure (`04/12/2026 14:05`). */
export function formatDateTime(iso: string | Date): string {
  const date = iso instanceof Date ? iso : new Date(iso);
  return Number.isNaN(date.getTime()) ? "—" : DATE_TIME_FORMAT.format(date);
}

/**
 * Écart relatif (« il y a 3 min »).
 *
 * Utilisé pour la colonne « dernière connexion » et le journal : une date
 * absolue y est moins parlante qu'une ancienneté. Au-delà de 7 jours, on
 * revient à une date — « il y a 34 jours » n'aide personne.
 */
export function formatRelative(iso: string | Date, now: number = Date.now()): string {
  const date = iso instanceof Date ? iso : new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";

  const seconds = Math.floor((now - date.getTime()) / 1000);
  if (seconds < 0) return "à l'instant";
  if (seconds < 60) return "à l'instant";

  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `il y a ${minutes} min`;

  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `il y a ${hours} h`;

  const days = Math.floor(hours / 24);
  if (days === 1) return "hier";
  if (days < 7) return `il y a ${days} jours`;
  return formatDate(date);
}

/** Seuil sous lequel un pourcentage d'évolution ment plus qu'il n'informe. */
export const SMALL_BASE = 5;

export interface Delta {
  /** Écart absolu : `actuel - précédent`. */
  value: number;
  direction: "up" | "down" | "flat";
  /** Écart relatif (`-0.25` = −25 %). */
  ratio: number;
  /** Base trop petite : on affiche « était N » plutôt qu'un pourcentage. */
  smallBase: boolean;
  previous: number;
}

/**
 * Compare une valeur à sa période de référence.
 *
 * Retourne `null` quand la comparaison n'a pas de sens : pas d'historique
 * (`previous` absent) ou base nulle (aucun pourcentage calculable). Un écart
 * inventé est pire que pas d'écart : la console affiche alors la valeur seule.
 */
export function delta(current: number, previous: number | null | undefined): Delta | null {
  if (previous === null || previous === undefined) return null;
  if (!Number.isFinite(previous) || previous <= 0) return null;
  if (!Number.isFinite(current)) return null;

  const value = current - previous;
  return {
    value,
    direction: value === 0 ? "flat" : value > 0 ? "up" : "down",
    ratio: value / previous,
    smallBase: previous < SMALL_BASE,
    previous,
  };
}

/**
 * Libellé d'un écart (« ↑ +12 % », « était 3 », « stable »).
 *
 * La couleur sémantique est décidée par l'écran, pas ici : un écart de coût et
 * un écart d'effectif ne se lisent pas dans le même sens.
 */
export function formatDelta(change: Delta | null): string {
  if (!change) return "";
  if (change.smallBase) return `était ${formatCount(change.previous)}`;
  if (change.direction === "flat") return "stable";

  const sign = change.direction === "up" ? "+" : "−";
  const percent = Math.round(Math.abs(change.ratio) * 100);
  const arrow = change.direction === "up" ? "↑" : "↓";
  return `${arrow} ${sign}${percent} %`;
}
