/**
 * Types de la console d'administration.
 *
 * Ils reprennent **exactement** les schémas exposés par l'API (`app/core/schemas`)
 * pour les seules structures dont la console a besoin. Aucun type n'est inventé :
 * un champ absent du contrat serveur ne doit pas exister ici, sinon l'interface
 * affichera `undefined` sans que TypeScript ne proteste.
 */

/** Paire de jetons renvoyée par `/core/auth/login` et `/core/auth/select-agency`. */
export interface Token {
  access_token: string;
  refresh_token: string;
  token_type?: string;
  expires_in: number;
  /** Établissement porté par le jeton (`null` tant que le choix est en attente). */
  agency_id?: number | null;
  /** `true` : le jeton n'autorise que l'écran de sélection. */
  requires_agency_selection?: boolean;
  agencies?: AgencySummary[];
}

export interface LoginRequest {
  email: string;
  password: string;
  company_code?: string;
}

/** Établissement proposé à la sélection (`/core/auth/agencies`). */
export interface AgencySummary {
  id: number;
  name: string;
  code?: string | null;
  is_headquarters: boolean;
  is_active: boolean;
  city?: string | null;
  can_admin?: boolean;
}

export interface Role {
  id: number;
  name: string;
  code: string;
  description?: string | null;
  is_system: boolean;
  is_global: boolean;
  is_active: boolean;
}

/** Établissement actif, tel qu'exposé dans `/core/auth/me`. */
export interface Agency {
  id: number;
  company_id: number;
  name: string;
  code?: string | null;
  short_code?: string | null;
  is_headquarters: boolean;
  is_active: boolean;
  is_archived?: boolean;
  address?: Record<string, unknown>;
}

/** Profil connecté (`/core/auth/me` → `UserReadWithRoles`). */
export interface CurrentUser {
  id: number;
  email: string;
  phone?: string | null;
  first_name: string;
  last_name: string;
  company_id: number;
  agency_id?: number | null;
  is_active: boolean;
  is_verified: boolean;
  is_superuser: boolean;
  /** Un administrateur doit changer son mot de passe à la première connexion. */
  must_change_password?: boolean;
  roles: Role[];
  permissions: string[];
  agency?: Agency | null;
  agencies?: AgencySummary[];
  requires_agency_selection?: boolean;
}

// --------------------------------------------------------------------------- //
// Console — indicateurs (GET /core/admin/overview)
// --------------------------------------------------------------------------- //
export interface AdminAccounts {
  total: number;
  active: number;
  suspended: number;
  without_role: number;
  never_connected: number;
  created_last_30_days: number;
  created_previous_30_days: number;
}

export interface AdminEstablishments {
  total: number;
  active: number;
  archived: number;
  without_user: number;
}

export interface AdminRoles {
  total: number;
  custom: number;
  in_use: number;
}

export interface AdminSessions {
  revoked_last_7_days: number;
  revoked_previous_7_days: number;
}

export interface AdminProducts {
  disabled: number;
  agencies_affected: number;
  catalogue_total: number;
}

export interface AdminAttentionItem {
  key: string;
  label: string;
  count: number;
  href: string;
  severity: "warning" | "info";
}

export interface AdminOverview {
  generated_at: string;
  scope_company_id: number | null;
  accounts: AdminAccounts;
  establishments: AdminEstablishments;
  roles: AdminRoles;
  sessions: AdminSessions;
  /** `null` si le module catalogue n'est pas chargé. */
  products?: AdminProducts | null;
  attention: AdminAttentionItem[];
}

/** Ligne du journal d'administration (`/core/admin/activity` et `/audit`). */
export interface AdminActivityItem {
  id: number;
  created_at: string;
  action: string;
  entity_type: string;
  entity_id?: number | null;
  user_id?: number | null;
  user_email?: string | null;
  ip_address?: string | null;
}

/** Page du journal filtrable (`GET /core/admin/audit`). */
export interface AdminAuditPage {
  items: AdminActivityItem[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

/** Action réellement présente dans le journal (`GET /core/admin/audit/actions`). */
export interface AdminAuditAction {
  action: string;
  count: number;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  skip: number;
  limit: number;
  has_more: boolean;
}

// --------------------------------------------------------------------------- //
// Console — comptes (phase 3)
// --------------------------------------------------------------------------- //
/** Rôle réduit, tel que renvoyé dans une liste de comptes. */
export interface RoleBrief {
  id: number;
  name: string;
  code: string;
  is_system: boolean;
}

export interface UserAdmin {
  id: number;
  email: string;
  phone?: string | null;
  first_name: string;
  last_name: string;
  is_active: boolean;
  is_verified: boolean;
  company_id: number;
  agency_id?: number | null;
  /** Code de deux caractères porté par les devis établis sans internet. */
  short_code?: string | null;
  is_superuser: boolean;
  /** Mot de passe initial non encore changé par l'utilisateur. */
  must_change_password: boolean;
  /** Dernière connexion réussie (`null` = jamais connecté). */
  last_login_at?: string | null;
  created_at: string;
  updated_at: string;
  roles: RoleBrief[];
  agency_name?: string | null;
  /** Établissements affectés (établissement principal inclus). */
  agency_ids: number[];
}

export interface UserAdminDetail extends UserAdmin {
  /** Le compte a agi : la suppression physique est refusée (Q-06). */
  has_history: boolean;
}

export interface UserAdminCreated extends UserAdminDetail {
  /** Mot de passe généré, affiché **une seule fois**. */
  generated_password?: string | null;
}

export interface CreateUserPayload {
  email: string;
  first_name: string;
  last_name: string;
  company_id: number;
  phone?: string | null;
  /** Absent ⇒ le serveur génère le mot de passe et impose son changement. */
  password?: string | null;
  role_ids?: number[];
  agency_ids?: number[];
  agency_id?: number | null;
}

// --------------------------------------------------------------------------- //
// Console — rôles (phase 4)
// --------------------------------------------------------------------------- //
export interface PermissionBrief {
  id: number;
  resource: string;
  action: string;
  description?: string | null;
}

/** Rôle avec ses compteurs (liste de la console). */
export interface RoleSummary extends Role {
  permission_count: number;
  user_count: number;
  company_id?: number;
  created_at?: string;
  updated_at?: string;
}

/** Fiche d'un rôle : ses permissions réelles. */
export interface RoleDetail extends RoleSummary {
  permissions: PermissionBrief[];
}

export interface CreateRolePayload {
  name: string;
  code: string;
  description?: string | null;
  permission_ids: number[];
}

// --------------------------------------------------------------------------- //
// Console — établissements (phase 5)
// --------------------------------------------------------------------------- //
export interface AgencyAdmin extends Agency {
  short_code?: string | null;
  phone?: string | null;
  email?: string | null;
  slogan?: string | null;
  ncc?: string | null;
  rccm?: string | null;
  share_capital?: string | null;
  /** Date d'archivage (`null` = actif). */
  archived_at?: string | null;
  /** Comptes affectés (affectation ou rattachement principal). */
  user_count: number;
  created_at?: string;
  updated_at?: string;
}

export interface AgencyAdminPayload {
  name: string;
  short_code: string;
  code?: string | null;
  phone?: string | null;
  email?: string | null;
  slogan?: string | null;
  ncc?: string | null;
  rccm?: string | null;
  share_capital?: string | null;
  is_active?: boolean;
  is_headquarters?: boolean;
  address?: Record<string, unknown>;
}

/** Membre d'un établissement (`GET /core/agencies/{id}/users`). */
export interface AgencyMember {
  id: number;
  email: string;
  first_name: string;
  last_name: string;
  is_active: boolean;
  is_superuser: boolean;
  agency_id?: number | null;
  group_admin: boolean;
  group_auditor: boolean;
}

// --------------------------------------------------------------------------- //
// Console — catalogue par établissement (phase 6)
// --------------------------------------------------------------------------- //
export interface AvailabilityItem {
  product_id: number;
  reference: string;
  name: string;
  category_id?: number | null;
  category_name?: string | null;
  /** Statut du produit au socle (`draft` = jamais vendable, R-43). */
  status?: string | null;
  /** Disponibilité **effective** pour cet établissement. */
  is_active_for_agency: boolean;
  /** Produit activé à la vente au niveau du socle. */
  enable_sales: boolean;
}

export interface AvailabilityPage {
  agency_id: number;
  items: AvailabilityItem[];
  total: number;
  skip: number;
  limit: number;
  /** Total de produits retirés sur ce site, indépendant du filtre courant. */
  disabled_total: number;
}

export interface AvailabilitySummaryItem {
  agency_id: number;
  disabled_products: number;
}

export interface AvailabilitySummary {
  items: AvailabilitySummaryItem[];
  total_disabled: number;
  agencies_affected: number;
  products_total: number;
}

export interface AvailabilityResult {
  agency_id: number;
  products: number;
  disabled: number;
  enabled: number;
}




