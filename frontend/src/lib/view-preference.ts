/**
 * Préférence d'affichage des listes — cartes ou tableau (lot L1-bis).
 *
 * Les listes métier (Contacts, Stock, Catalogue, Achats, Paie) doivent pouvoir
 * être parcourues en cartes (lecture rapide, peu de colonnes) ou en tableau
 * (comparaison, tri, colonnes nombreuses). Ce module contient la seule logique
 * qui mérite d'être testée : la normalisation de la valeur et sa persistance.
 *
 * Le choix de l'utilisateur est mémorisé par ressource (`primat.view.contacts`),
 * pour qu'ouvrir le catalogue en tableau n'impose pas le tableau aux contacts.
 */

/** Mode d'affichage d'une liste. */
export type ViewMode = "cards" | "table";

/** Modes acceptés (utile pour valider une entrée externe). */
export const VIEW_MODES: readonly ViewMode[] = ["cards", "table"] as const;

/** Mode par défaut : cartes, c'est le rendu historique des fiches. */
export const DEFAULT_VIEW: ViewMode = "cards";

/**
 * Normalise une valeur lue du stockage local.
 *
 * Tolère les libellés français et les anciennes valeurs (`grid`), et retombe
 * sur `fallback` pour tout ce qui n'est pas reconnu — un stockage corrompu ne
 * doit jamais casser l'affichage.
 */
export function parseView(
  value: string | null | undefined,
  fallback: ViewMode = DEFAULT_VIEW,
): ViewMode {
  if (!value) return fallback;
  const normalized = value.trim().toLowerCase();
  if (normalized === "table" || normalized === "tableau") return "table";
  if (normalized === "cards" || normalized === "cartes" || normalized === "grid") return "cards";
  return fallback;
}

/** Mode suivant, pour un bouton à bascule simple. */
export function nextView(current: ViewMode): ViewMode {
  return current === "cards" ? "table" : "cards";
}

/** Clé de stockage d'une ressource (`contacts` → `primat.view.contacts`). */
export function viewStorageKey(resource: string): string {
  return `primat.view.${resource.trim()}`;
}

/** Sous-ensemble de `Storage` suffisant, pour injecter un faux stockage en test. */
export interface ViewStorage {
  getItem: (key: string) => string | null;
  setItem: (key: string, value: string) => void;
}

function resolveStorage(storage?: ViewStorage | null): ViewStorage | null {
  if (storage !== undefined) return storage;
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage;
  } catch {
    // Mode privé / stockage bloqué : on reste sur le défaut.
    return null;
  }
}

/** Lit la préférence mémorisée ; `fallback` si absente ou illisible. */
export function readStoredView(
  resource: string,
  fallback: ViewMode = DEFAULT_VIEW,
  storage?: ViewStorage | null,
): ViewMode {
  const store = resolveStorage(storage);
  if (!store) return fallback;
  try {
    return parseView(store.getItem(viewStorageKey(resource)), fallback);
  } catch {
    return fallback;
  }
}

/** Mémorise la préférence ; silencieux si le stockage refuse d'écrire. */
export function writeStoredView(
  resource: string,
  view: ViewMode,
  storage?: ViewStorage | null,
): void {
  const store = resolveStorage(storage);
  if (!store) return;
  try {
    store.setItem(viewStorageKey(resource), view);
  } catch {
    // Quota ou stockage bloqué : la préférence n'est simplement pas retenue.
  }
}
