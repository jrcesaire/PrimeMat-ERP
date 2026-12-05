/**
 * Filtres de la liste des comptes — logique **pure** et testée.
 *
 * Deux principes :
 * 1. l'état de la liste vit dans l'**URL** (filtres, page, onglet) : un lien
 *    partagé reproduit l'écran, le bouton « retour » fonctionne ;
 * 2. la traduction URL → paramètres d'API est faite ici, à un seul endroit, pour
 *    que l'accueil de la console puisse pointer une liste déjà filtrée
 *    (`?sans_role=1`) sans que l'écran réinvente sa propre grammaire.
 */

export const PAGE_SIZE = 25;

export type StatutFilter = "tous" | "actif" | "suspendu";

export interface UserFilters {
  q: string;
  statut: StatutFilter;
  sansRole: boolean;
  jamaisConnecte: boolean;
  roleId: number | null;
  agencyId: number | null;
  page: number;
}

export const EMPTY_FILTERS: UserFilters = {
  q: "",
  statut: "tous",
  sansRole: false,
  jamaisConnecte: false,
  roleId: null,
  agencyId: null,
  page: 1,
};

/** Valeur exploitable d'un paramètre d'URL (tableau ou chaîne). */
function read(
  params: URLSearchParams | Record<string, string | string[] | undefined>,
  key: string,
): string {
  if (params instanceof URLSearchParams) return params.get(key) ?? "";
  const raw = params[key];
  if (Array.isArray(raw)) return raw[0] ?? "";
  return raw ?? "";
}

function positiveInt(value: string): number | null {
  const parsed = Number.parseInt(value, 10);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : null;
}

/** Lit les filtres depuis l'URL ; toute valeur inconnue retombe sur le défaut. */
export function parseUserFilters(
  params: URLSearchParams | Record<string, string | string[] | undefined>,
): UserFilters {
  const statutRaw = read(params, "statut");
  const statut: StatutFilter =
    statutRaw === "actif" || statutRaw === "suspendu" ? statutRaw : "tous";

  const flag = (key: string) => {
    const value = read(params, key);
    return value === "1" || value === "true";
  };

  return {
    q: read(params, "q").trim(),
    statut,
    sansRole: flag("sans_role"),
    jamaisConnecte: flag("jamais_connecte"),
    roleId: positiveInt(read(params, "role")),
    agencyId: positiveInt(read(params, "etablissement")),
    page: positiveInt(read(params, "page")) ?? 1,
  };
}

/** Paramètres d'API correspondants (les seuls que l'écran transmet). */
export function toApiParams(filters: UserFilters): Record<string, string | number | boolean> {
  const params: Record<string, string | number | boolean> = {
    skip: (filters.page - 1) * PAGE_SIZE,
    limit: PAGE_SIZE,
    sort: "name",
    order: "asc",
  };
  if (filters.q) params.q = filters.q;
  if (filters.statut === "actif") params.is_active = true;
  if (filters.statut === "suspendu") params.is_active = false;
  if (filters.sansRole) params.without_role = true;
  if (filters.jamaisConnecte) params.never_connected = true;
  if (filters.roleId !== null) params.role_id = filters.roleId;
  if (filters.agencyId !== null) params.agency_id = filters.agencyId;
  return params;
}

/**
 * Construit un lien vers la liste en conservant les filtres courants.
 *
 * `patch` remplace les clés fournies ; une valeur vide ou `null` supprime le
 * paramètre. Toute modification de filtre **ramène à la page 1** : rester en
 * page 4 après avoir changé de filtre n'a aucun sens.
 */
export function buildUserHref(
  filters: UserFilters,
  patch: Partial<UserFilters> = {},
): string {
  const next: UserFilters = { ...filters, ...patch };
  const filterChanged = Object.keys(patch).some((key) => key !== "page");
  const page = filterChanged ? 1 : next.page;

  const params = new URLSearchParams();
  if (next.q) params.set("q", next.q);
  if (next.statut !== "tous") params.set("statut", next.statut);
  if (next.sansRole) params.set("sans_role", "1");
  if (next.jamaisConnecte) params.set("jamais_connecte", "1");
  if (next.roleId !== null) params.set("role", String(next.roleId));
  if (next.agencyId !== null) params.set("etablissement", String(next.agencyId));
  if (page > 1) params.set("page", String(page));

  const query = params.toString();
  return query ? `/console/utilisateurs?${query}` : "/console/utilisateurs";
}

/** Y a-t-il au moins un filtre actif ? (pour proposer « Effacer les filtres ») */
export function hasActiveFilters(filters: UserFilters): boolean {
  return Boolean(
    filters.q ||
      filters.statut !== "tous" ||
      filters.sansRole ||
      filters.jamaisConnecte ||
      filters.roleId !== null ||
      filters.agencyId !== null,
  );
}

/** Nombre total de pages, jamais moins d'une. */
export function pageCount(total: number): number {
  return Math.max(1, Math.ceil(total / PAGE_SIZE));
}

/** Initiales pour l'avatar de liste (`AK`). */
export function initials(firstName: string, lastName: string): string {
  const first = (firstName || "").trim().charAt(0);
  const last = (lastName || "").trim().charAt(0);
  return `${first}${last}`.toUpperCase() || "?";
}

export function displayName(firstName: string, lastName: string): string {
  return `${firstName ?? ""} ${lastName ?? ""}`.trim();
}
