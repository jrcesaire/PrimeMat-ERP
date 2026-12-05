/**
 * Journal d'administration — libellés et paramètres de filtre.
 *
 * Deux responsabilités, toutes deux testables sans navigateur :
 *
 * 1. **Traduire** un code d'action (`agency.archive`) en phrase lisible, avec
 *    repli sur le code brut plutôt qu'un libellé vide — une action inconnue doit
 *    rester lisible par qui enquête ;
 * 2. **Construire la période** envoyée au serveur. La borne de fin est
 *    **exclusive** côté API : on envoie donc le lendemain à minuit, sinon les
 *    entrées du dernier jour après 00:00 seraient perdues.
 */

export const ACTION_LABELS: Record<string, string> = {
  "user.create": "Compte créé",
  "user.update": "Compte modifié",
  "user.roles": "Rôles d'un compte modifiés",
  "user.agencies": "Établissements d'un compte modifiés",
  "user.revoke": "Accès révoqué",
  "user.reactivate": "Accès rétabli",
  "user.reset_password": "Mot de passe réinitialisé",
  "user.delete": "Compte supprimé",
  "role.create": "Rôle créé",
  "role.update": "Rôle modifié",
  "role.duplicate": "Rôle dupliqué",
  "role.delete": "Rôle supprimé",
  "agency.create": "Établissement créé",
  "agency.update": "Établissement modifié",
  "agency.archive": "Établissement archivé",
  "agency.restore": "Établissement restauré",
  "agency.members_add": "Comptes affectés à un site",
  "agency.members_remove": "Compte retiré d'un site",
  "agency.group_role": "Délégation groupe modifiée",
  "product_availability.update": "Produit activé/désactivé pour un site",
  "product_availability.bulk": "Catalogue d'un site modifié en masse",
};

/** Libellé français d'une action ; le code brut si elle est inconnue. */
export function describeAction(action: string): string {
  return ACTION_LABELS[action] ?? action;
}

/** Date `YYYY-MM-DD` → minuit UTC du jour même. */
export function startOfDay(value: string): string | null {
  if (!value) return null;
  const parsed = new Date(`${value}T00:00:00.000Z`);
  return Number.isNaN(parsed.getTime()) ? null : parsed.toISOString();
}

/** Date `YYYY-MM-DD` → minuit UTC du **lendemain** (borne exclusive). */
export function endOfDayExclusive(value: string): string | null {
  const start = startOfDay(value);
  if (!start) return null;
  const parsed = new Date(start);
  parsed.setUTCDate(parsed.getUTCDate() + 1);
  return parsed.toISOString();
}

export interface AuditFilters {
  action: string;
  actor: string;
  entityType: string;
  from: string;
  to: string;
  page: number;
  pageSize?: number;
}

/** Paramètres de requête — seules les valeurs renseignées sont envoyées. */
export function buildAuditParams(filters: AuditFilters): Record<string, string | number> {
  const params: Record<string, string | number> = {
    page: Math.max(1, filters.page),
    page_size: filters.pageSize ?? 25,
  };
  if (filters.action) params.action = filters.action;
  if (filters.actor.trim()) params.actor = filters.actor.trim();
  if (filters.entityType) params.entity_type = filters.entityType;

  const from = startOfDay(filters.from);
  if (from) params.date_from = from;
  const to = endOfDayExclusive(filters.to);
  if (to) params.date_to = to;

  return params;
}

/** Une période est-elle incohérente (fin avant début) ? */
export function periodError(from: string, to: string): string | null {
  if (!from || !to) return null;
  if (to < from) return "La fin de période précède son début.";
  return null;
}
