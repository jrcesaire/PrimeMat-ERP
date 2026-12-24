/**
 * Socle partagé vs version locale — logique pure (D-06, copy-on-write).
 *
 * Conventions du backend (`core/services/copy_on_write.py`) :
 *
 * - ``agency_id`` nul et ``override_of_id`` nul → **ligne du socle**, partagée
 *   par tous les établissements de l'entreprise ;
 * - ``override_of_id`` renseigné → **surcharge** : version locale d'une ligne du
 *   socle, propre à l'établissement actif ;
 * - ``agency_id`` renseigné sans ``override_of_id`` → **ligne locale**, créée sur
 *   le site : elle ne concerne que lui, rien à signaler à l'écran.
 *
 * Isolé du React pour être testable (environnement `node` de Jest) et partagé
 * par les listes Clients / Catalogue et leurs fiches.
 */

/** Nature d'une fiche au regard du socle partagé. */
export type SocleState = "group" | "personalized" | "local";

/** Champs suffisants pour décider de l'état d'une fiche. */
export interface SocleAware {
  agency_id?: number | null;
  override_of_id?: number | null;
}

/**
 * État d'une fiche vis-à-vis du socle.
 *
 * ``null`` quand la fiche n'est pas chargée : l'appelant n'affiche rien plutôt
 * que de supposer qu'il s'agit du socle.
 */
export function socleState(
  row: SocleAware | null | undefined,
): SocleState | null {
  if (!row) return null;
  if (row.override_of_id != null) return "personalized";
  if (row.agency_id == null) return "group";
  return "local";
}

export interface SocleBadgeSpec {
  /** Libellé affiché dans la pastille. */
  label: string;
  /** Classes de couleur (jetons de thème). */
  tone: string;
  /** Explication au survol. */
  hint: string;
}

/** Pastille par état — `null` pour une ligne purement locale. */
export const SOCLE_BADGES: Record<SocleState, SocleBadgeSpec | null> = {
  group: {
    label: "Groupe",
    tone: "bg-info-soft text-info",
    hint:
      "Fiche partagée par tous les établissements. La modifier créera une " +
      "version propre à cet établissement.",
  },
  personalized: {
    label: "Personnalisé",
    tone: "bg-primary-soft text-primary",
    hint:
      "Version propre à cet établissement. La version du groupe reste " +
      "inchangée pour les autres sites.",
  },
  local: null,
};

/** Pastille à afficher pour une fiche (aucune si elle est locale). */
export function socleBadge(
  row: SocleAware | null | undefined,
): SocleBadgeSpec | null {
  const state = socleState(row);
  return state ? SOCLE_BADGES[state] : null;
}

/**
 * « Rétablir la version groupe » n'a de sens que sur une surcharge : supprimer
 * une ligne locale ou une ligne du socle serait une autre opération.
 */
export function canRestoreGroupVersion(
  row: SocleAware | null | undefined,
): boolean {
  return socleState(row) === "personalized";
}

/**
 * Retrouve une fiche par son identifiant dans une liste d'établissement.
 *
 * Une surcharge y remplace la ligne du groupe, alors que les documents déjà
 * enregistrés désignent toujours cette dernière.
 */
export function findSocleRow<
  T extends { id: number; override_of_id?: number | null },
>(rows: readonly T[], id: number | null | undefined): T | undefined {
  if (id == null) return undefined;
  return (
    rows.find((row) => row.id === id) ??
    rows.find((row) => row.override_of_id === id)
  );
}
