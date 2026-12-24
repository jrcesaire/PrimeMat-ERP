/**
 * Sélection de l'établissement après connexion — logique pure.
 *
 * Le backend émet un jeton « en attente de choix » (``pending_agency``) lorsque
 * l'utilisateur a accès à plusieurs établissements : ce jeton n'autorise que
 * les routes ``/auth/*``. Toute autre requête répond ``403 agency_required``.
 *
 * Ces fonctions sont isolées du React pour être testables (environnement
 * `node` de Jest) et réutilisées par le hook de connexion, l'écran de
 * sélection et le garde de route.
 */

/** Écran de sélection de l'établissement. */
export const AGENCY_SELECTION_PATH = "/select-agency";

/** Écran de configuration initiale de l'entreprise. */
export const COMPANY_SETUP_PATH = "/setup/company";

/** Jeton minimal suffisant pour décider de l'aiguillage. */
export interface TokenScope {
  requires_agency_selection?: boolean;
  agency_id?: number | null;
}

/**
 * Le jeton exige-t-il encore un choix d'établissement ?
 *
 * Vrai si le serveur l'a marqué en attente, ou si plusieurs établissements sont
 * connus sans qu'aucun ne soit actif (jeton partiel / réponse dégradée).
 */
export function isAgencyPending(token: TokenScope | null | undefined): boolean {
  if (!token) return false;
  return token.requires_agency_selection === true;
}

/**
 * Destination après une connexion réussie.
 *
 * Ordre de priorité : configuration de l'entreprise, puis choix de
 * l'établissement, puis tableau de bord.
 */
export function resolvePostLoginRoute(options: {
  requiresAgencySelection?: boolean;
  needsCompanySetup?: boolean;
}): string {
  if (options.needsCompanySetup) return COMPANY_SETUP_PATH;
  if (options.requiresAgencySelection) return AGENCY_SELECTION_PATH;
  return "/";
}

/** Écran de sélection ouvert volontairement, pour changer de site. */
export const AGENCY_SWITCH_PATH = `${AGENCY_SELECTION_PATH}?switch=1`;

/** L'écran a-t-il été ouvert par « Changer d'établissement » ? */
export function isAgencySwitch(search: string): boolean {
  return new URLSearchParams(search).get("switch") === "1";
}

/**
 * Un utilisateur déjà « posé » sur un établissement ne doit pas revoir
 * l'écran de sélection (accès direct par URL) — sauf s'il demande à changer.
 */
export function shouldLeaveAgencySelection(
  user: TokenScope | null | undefined,
  switching = false,
): boolean {
  if (!user || switching) return false;
  if (user.requires_agency_selection) return false;
  return typeof user.agency_id === "number";
}

/** Profil minimal suffisant pour décider de l'accès aux réglages du groupe. */
export interface SettingsScope {
  is_superuser?: boolean;
  permissions?: string[] | null;
}

/**
 * L'utilisateur peut-il ouvrir les paramètres du groupe avant d'avoir choisi
 * un établissement ?
 *
 * Même règle que le rail des Paramètres : superadministrateur, ou détenteur de
 * `agency:view` / `agency:create` (rôles `group_admin`, `group_auditor`). Les
 * autres profils voient simplement les cartes de choix.
 */
export function canOpenGroupSettings(
  user: SettingsScope | null | undefined,
): boolean {
  if (!user) return false;
  if (user.is_superuser === true) return true;
  const permissions = user.permissions ?? [];
  return (
    permissions.includes("agency:view") || permissions.includes("agency:create")
  );
}
