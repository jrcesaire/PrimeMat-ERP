/**
 * Fiches archivées — logique pure.
 *
 * Une fiche qui a servi ne se supprime pas : elle s'archive. Elle quitte alors
 * les listes de choix, mais les listes complètes la contiennent toujours, pour
 * que son nom reste lisible sur les anciens documents.
 */

/** Produit (`status`) ou tiers (`is_active`). */
export interface Archivable {
  status?: string | null;
  is_active?: boolean | null;
}

export function isArchived(row: Archivable): boolean {
  return row.status === "archived" || row.is_active === false;
}

/** Fiches proposées au choix ; `keepId` garde celle déjà retenue par le document. */
export function selectable<T extends Archivable & { id: number }>(
  rows: readonly T[],
  keepId?: number | null,
): T[] {
  return rows.filter((row) => !isArchived(row) || row.id === keepId);
}

/** Vrai si le serveur refuse la suppression parce que la fiche a servi. */
export function isRecordInUse(error: unknown): boolean {
  const response = (error as { response?: { status?: number; data?: { code?: string } } } | null)
    ?.response;
  return response?.status === 409 && response.data?.code === "record_in_use";
}
