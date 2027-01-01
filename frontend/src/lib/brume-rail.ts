/**
 * Calculs du menu « Brume » — fonctions pures, testées sans rendu.
 */

/** Hauteur d'une entrée, espace entre deux entrées et marge du menu (px). */
const ENTRY_HEIGHT = 56;
const ENTRY_GAP = 8;
const RAIL_PADDING = 8;

/** Nombre d'entrées, bouton « Plus » compris, qui tiennent dans la hauteur. */
export function railCapacity(height: number): number {
  const free = height - 2 * RAIL_PADDING + ENTRY_GAP;
  return Math.max(2, Math.floor(free / (ENTRY_HEIGHT + ENTRY_GAP)));
}

/**
 * Répartit les modules entre le menu et « Plus », qui occupe toujours la
 * dernière place (il porte aussi « Toutes les applications »).
 */
export function splitModules<T>(
  modules: T[],
  capacity: number,
): { shown: T[]; hidden: T[] } {
  const room = Math.max(1, capacity - 1);
  return { shown: modules.slice(0, room), hidden: modules.slice(room) };
}
