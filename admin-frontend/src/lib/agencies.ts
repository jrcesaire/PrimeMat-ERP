/**
 * Règles d'affichage des établissements — logique pure et testée.
 *
 * Le serveur reste seul juge (il refuse l'archivage d'un siège, du dernier site
 * actif ou d'un site portant des pièces). Ces fonctions servent uniquement à
 * **prévenir avant l'appel** : un bouton qui échoue sans explication est une
 * mauvaise interface, un bouton qui annonce pourquoi est correct.
 */
import type { AgencyAdmin } from "@/lib/types";

/** Le code court : 3 caractères alphanumériques (préfixe de numérotation, D-03). */
export const SHORT_CODE_PATTERN = /^[A-Za-z0-9]{3}$/;

/** Message d'erreur du code court, ou `null` s'il est valide. */
export function shortCodeError(value: string): string | null {
  const code = value.trim();
  if (!code) return "Le code établissement est obligatoire.";
  if (!SHORT_CODE_PATTERN.test(code)) {
    return "Le code doit contenir exactement 3 lettres ou chiffres.";
  }
  return null;
}

/** Normalise une saisie de code court (`yop` → `YOP`). */
export function normalizeShortCode(value: string): string {
  return value.trim().toUpperCase();
}

export type ArchiveBlocker = "already_archived" | "headquarters" | "last_active";

/**
 * Pourquoi l'archivage est déconseillé — `null` s'il est possible.
 *
 * `activeCount` est le nombre de sites **actifs et non archivés** de
 * l'entreprise, l'établissement courant inclus.
 */
export function archiveBlocker(
  agency: Pick<AgencyAdmin, "is_archived" | "is_headquarters">,
  activeCount: number,
): ArchiveBlocker | null {
  if (agency.is_archived) return "already_archived";
  if (agency.is_headquarters) return "headquarters";
  if (activeCount <= 1) return "last_active";
  return null;
}

export const ARCHIVE_BLOCKER_MESSAGES: Record<ArchiveBlocker, string> = {
  already_archived: "Cet établissement est déjà archivé.",
  headquarters:
    "Le siège ne peut pas être archivé : désignez d'abord un autre siège.",
  last_active:
    "C'est le dernier établissement actif : l'entreprise n'aurait plus de site.",
};

/** Libellé court d'un établissement : « YOP · Yopougon ». */
export function agencyLabel(agency: Pick<AgencyAdmin, "name" | "short_code">): string {
  return agency.short_code ? `${agency.short_code} · ${agency.name}` : agency.name;
}

/** Nombre de sites actifs (non archivés) parmi une liste. */
export function activeAgencyCount(agencies: AgencyAdmin[]): number {
  return agencies.filter((agency) => !agency.is_archived && agency.is_active).length;
}

/** Le siège d'abord, puis l'ordre alphabétique (miroir du tri serveur). */
export function sortAgencies(agencies: AgencyAdmin[]): AgencyAdmin[] {
  return [...agencies].sort(
    (left, right) =>
      Number(right.is_headquarters) - Number(left.is_headquarters) ||
      Number(left.is_archived) - Number(right.is_archived) ||
      left.name.localeCompare(right.name, "fr"),
  );
}
