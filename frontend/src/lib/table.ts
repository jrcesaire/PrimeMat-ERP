/**
 * Logique de tableau — tri, pagination, sérialisation des paramètres.
 *
 * Fonctions **pures** (aucun accès au DOM ni au réseau) : c'est ce qui rend le
 * comportement des listes testable, et ce qui évite de réécrire la même
 * mécanique dans chaque page (lot L1).
 */

/** Sens d'un tri. */
export type SortDirection = "asc" | "desc";

/** État de tri : aucune colonne (`key = null`) = ordre renvoyé par l'API. */
export interface SortState {
  key: string | null;
  direction: SortDirection;
}

/** État de tri neutre. */
export const NO_SORT: SortState = { key: null, direction: "asc" };

/**
 * Compare deux valeurs de façon stable et prévisible.
 *
 * - `null`/`undefined` sont toujours en dernier ;
 * - nombres et dates (`YYYY-MM-DD…`) sont comparés numériquement ;
 * - chaînes comparées avec `localeCompare` en français (accents corrects).
 */
export function compareValues(a: unknown, b: unknown): number {
  const aEmpty = a === null || a === undefined || a === "";
  const bEmpty = b === null || b === undefined || b === "";
  if (aEmpty && bEmpty) return 0;
  if (aEmpty) return 1;
  if (bEmpty) return -1;

  if (typeof a === "number" && typeof b === "number") return a - b;

  if (typeof a === "string" && typeof b === "string") {
    const aDate = Date.parse(a);
    const bDate = Date.parse(b);
    // Dates ISO (AAAA-MM-JJ…) : comparaison chronologique
    if (!Number.isNaN(aDate) && !Number.isNaN(bDate) && /^\d{4}-\d{2}-\d{2}/.test(a)) {
      return aDate - bDate;
    }
    return a.localeCompare(b, "fr", { numeric: true, sensitivity: "base" });
  }

  return String(a).localeCompare(String(b), "fr", { numeric: true });
}

/**
 * Trie une copie des lignes selon l'état de tri.
 *
 * @param accessor fonction qui extrait la valeur triable d'une ligne
 */
export function sortRows<T>(
  rows: readonly T[],
  sort: SortState,
  accessor: (row: T, key: string) => unknown,
): T[] {
  if (!sort.key) return [...rows];
  const factor = sort.direction === "asc" ? 1 : -1;
  return [...rows].sort(
    (left, right) => factor * compareValues(accessor(left, sort.key as string), accessor(right, sort.key as string)),
  );
}

/**
 * Cycle de tri d'une colonne : `asc` → `desc` → aucun tri.
 *
 * Changer de colonne repart toujours en `asc`.
 */
export function nextSort(current: SortState, key: string): SortState {
  if (current.key !== key) return { key, direction: "asc" };
  if (current.direction === "asc") return { key, direction: "desc" };
  return NO_SORT;
}

/** Nombre de pages (au moins 1, même sans ligne). */
export function pageCountOf(total: number, pageSize: number): number {
  if (pageSize <= 0) return 1;
  return Math.max(1, Math.ceil(total / pageSize));
}

/** Ramène un numéro de page dans les bornes `1..pageCount`. */
export function clampPage(page: number, pageCount: number): number {
  if (!Number.isFinite(page)) return 1;
  return Math.min(Math.max(1, Math.trunc(page)), Math.max(1, pageCount));
}

/**
 * Construit une chaîne de requête en omettant les valeurs vides.
 *
 * Utilisé pour appeler l'API sans envoyer `q=` ni `sort=` inutiles.
 */
export function buildQueryString(params: Record<string, unknown>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
    search.set(key, String(value));
  }
  return search.toString();
}

/** Sérialise un tri pour l'URL ou l'API (`reference:desc`). */
export function sortToParam(sort: SortState): string | null {
  return sort.key ? `${sort.key}:${sort.direction}` : null;
}

/** Relit un tri depuis une chaîne (`reference:desc`). */
export function parseSortParam(value: string | null | undefined): SortState {
  if (!value) return NO_SORT;
  const [key, direction] = value.split(":");
  if (!key) return NO_SORT;
  return { key, direction: direction === "desc" ? "desc" : "asc" };
}
