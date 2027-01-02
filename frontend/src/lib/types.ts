/**
 * Types partagés entre le frontend et le backend.
 */

import type { ChartOfAccounts } from "./accounting-charts";

export interface User {
  id: number;
  email: string;
  phone?: string;
  first_name: string;
  last_name: string;
  full_name?: string;
  is_active: boolean;
  is_verified: boolean;
  is_superuser: boolean;
  company_id: number;
  agency_id?: number;
  created_at: string;
  updated_at: string;
}

/** Membre d'un établissement, avec ses rôles de portée groupe (D-02 / D-09). */
export interface AgencyMember {
  id: number;
  email: string;
  first_name: string;
  last_name: string;
  is_active: boolean;
  is_superuser: boolean;
  agency_id?: number | null;
  /** Rôle « Administrateur groupe » (permission `agency:admin_all`). */
  group_admin: boolean;
  /** Rôle « Auditeur groupe » (permission `agency:view_all`, lecture seule). */
  group_auditor: boolean;
}

export interface UserWithRoles extends User {
  roles: Role[];
  permissions: string[];
  /** Établissement actif (issu du jeton). */
  agency?: Agency | null;
  /** Établissements autorisés pour cet utilisateur. */
  agencies?: AgencySummary[];
  /** `true` tant que le choix d'établissement n'est pas fait. */
  requires_agency_selection?: boolean;
  /**
   * `true` tant que le mot de passe provisoire n'a pas été changé (Q-14).
   * Le serveur refuse alors tout le reste : `403 password_change_required`.
   */
  must_change_password?: boolean;
}

/** Moyens de paiement proposés aux clients (`PaymentInfo` côté serveur). */
export interface PaymentInfo {
  bank_name?: string | null;
  account_holder?: string | null;
  rib?: string | null;
  iban?: string | null;
  swift?: string | null;
  mobile_operator?: string | null;
  mobile_number?: string | null;
  /** Image PNG ou JPEG en data URL */
  qr?: string | null;
}

export interface Company {
  id: number;
  name: string;
  code: string;
  domain?: string;
  phone?: string;
  email?: string;
  website?: string;
  address: Record<string, unknown>;
  /** Logo encodé en data URL (base64) */
  logo?: string | null;
  /** Établissement / agence principale (affiché à côté du nom) */
  establishment?: string | null;
  /** Slogan affiché sur les documents */
  slogan?: string | null;
  /** Numéro Compte Contribuable (NCC) */
  ncc?: string | null;
  /** RCCM */
  rccm?: string | null;
  /** Capital social */
  share_capital?: string | null;
  /** RIB, mobile money et QR imprimés sur les devis et les factures */
  payment_info?: PaymentInfo | null;
  /** Tribunal de commerce dont dépend l'entreprise */
  greffe?: string | null;
  /** Numéro de code importateur */
  importer_code?: string | null;
  /** Numéro de caisse sociale */
  social_security_code?: string | null;
  /** Code d'activité principale */
  activity_code?: string | null;
  /** Date d'arrêté des comptes (ex. « 31/12 ») */
  closing_date?: string | null;
  /** Durée de l'exercice en mois (12 = année civile) */
  fiscal_year_months?: number;
  /** Référentiel du plan comptable tenu par l'entreprise. */
  chart_of_accounts?: ChartOfAccounts;
  currency_code: string;
  tax_country?: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface Agency {
  id: number;
  company_id: number;
  name: string;
  code?: string;
  /** Code établissement sur 3 caractères (préfixe de numérotation, D-03). */
  short_code?: string | null;
  address: Record<string, unknown>;
  phone?: string;
  email?: string;
  /** Établissement archivé : n'est plus proposé. */
  is_archived?: boolean;
  is_active: boolean;
  /** Établissement siège (reçoit les données historiques). */
  is_headquarters?: boolean;
  /** Ville (extraite de l'adresse côté serveur). */
  city?: string | null;
  /** L'utilisateur administre-t-il tous les établissements ? */
  can_admin?: boolean;
  /** Identité propre à l'établissement, reprise sur ses documents. */
  logo?: string | null;
  slogan?: string | null;
  ncc?: string | null;
  rccm?: string | null;
  share_capital?: string | null;
  created_at: string;
  updated_at: string;
}

export interface Role {
  id: number;
  name: string;
  code: string;
  description?: string;
  is_system: boolean;
  is_global: boolean;
  company_id: number;
  is_active: boolean;
  created_at: string;
  updated_at: string;
  permissions: Permission[];
}

export interface Permission {
  id: number;
  resource: string;
  action: string;
  description?: string;
  company_id: number;
}

export interface Token {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  /**
   * Établissement actif porté par le jeton (`null` = aucun / choix en attente).
   * Le serveur revalide cette valeur à chaque requête.
   */
  agency_id?: number | null;
  /** `true` tant que l'utilisateur doit choisir son établissement. */
  requires_agency_selection?: boolean;
  /** Établissements autorisés, renseignés à la connexion. */
  agencies?: AgencySummary[];
}

/** Établissement proposé à la connexion. */
export interface AgencySummary {
  id: number;
  name: string;
  code?: string | null;
  is_headquarters: boolean;
  is_active: boolean;
  /** Ville (extraite de l'adresse côté serveur). */
  city?: string | null;
  /**
   * L'utilisateur administre-t-il tous les établissements ?
   * Absent de la fiche détaillée (`/core/agencies/{id}`), présent dans les
   * vues de sélection.
   */
  can_admin?: boolean;
}

/** Établissement complet (paramètres, en-tête). */

export interface LoginRequest {
  email: string;
  password: string;
  company_code?: string;
}

export interface ModuleInfo {
  name: string;
  version: string;
  status: string;
  is_active: boolean;
  config: Record<string, unknown>;
  installed_at?: string;
  activated_at?: string;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  skip: number;
  limit: number;
  has_more: boolean;
}

export interface Tax {
  id: number;
  name: string;
  code?: string;
  rate: number;
  type: string;
  is_exempt: boolean;
  is_active: boolean;
  is_default: boolean;
}

export interface Currency {
  code: string;
  name: string;
  symbol: string;
  decimal_places: number;
  is_active: boolean;
}

// Module status enum
export type ModuleStatus = "installed" | "active" | "inactive" | "not_installed";

// Catalogue types
export interface ProductCategory {
  id: number;
  name: string;
  code: string | null;
  description: string | null;
  parent_id: number | null;
  sale_mode: string;
  is_active: boolean;
  company_id: number;
}

export interface ProductUnit {
  id: number;
  name: string;
  code: string;
  symbol: string | null;
  is_active: boolean;
  company_id: number;
}

export interface Product {
  id: number;
  variants_count?: number;
  reference: string;
  barcode: string | null;
  name: string;
  description: string | null;
  category_id: number | null;
  brand: string | null;
  storage_type: string;
  purchase_unit_id: number | null;
  sale_unit_id: number | null;
  conversion_factor: number;
  sell_by_length: boolean;
  sale_mode: "unit" | "length" | "dual";
  is_bac_sheet: boolean;
  unit_length: number | null;
  price_per_meter: number | null;
  purchase_price: number | null;
  selling_price: number | null;
  margin_percent: number | null;
  tax_id: number | null;
  lead_time_days: number | null;
  reorder_point: number | null;
  primary_supplier_id: number | null;
  status: string;
  attributes: Record<string, any>;
  /** Clé de stockage de l'image principale (null = aucune image). */
  image_key?: string | null;
  image_content_type?: string | null;
  product_type?: string;
  billing_policy?: string;
  track_inventory?: boolean;
  enable_sales?: boolean;
  enable_pos?: boolean;
  enable_subscriptions?: boolean;
  enable_purchases?: boolean;
  is_shared?: boolean;
  internal_notes?: string | null;
  quote_description?: string | null;
  ecommerce_description?: string | null;
  purchase_description?: string | null;
  receipt_description?: string | null;
  delivery_description?: string | null;
  packaging?: string | null;
  tags?: string[];
  ecommerce_category_ids?: number[];
  is_published?: boolean;
  website_sequence?: number | null;
  ribbon?: string | null;
  purchase_control_policy?: string;
  weight?: number | null;
  volume?: number | null;
  customer_lead_time_days?: number | null;
  production_warehouse_id?: number | null;
  inventory_warehouse_id?: number | null;
  inventory_responsible_id?: number | null;
  company_id: number;
  /** Socle partagé (D-06) : `null` = ligne du groupe, visible de tous les sites. */
  agency_id?: number | null;
  /** Identifiant de la ligne du socle dont cet enregistrement est la version locale. */
  override_of_id?: number | null;
  created_at: string;
  updated_at: string;
}

/** Attribut envoyé au serveur : une propriété existante ou un libellé à créer. */
export interface ProductAttributePayload {
  property_id?: number;
  name?: string;
  values?: string[];
}

/** Charge utile de création/édition d'un produit (attributs inclus). */
export type ProductPayload = Partial<Product> & {
  product_attributes?: ProductAttributePayload[];
  taxes?: { tax_id: number; tax_type: "sale" | "purchase" }[];
  related?: { related_product_id: number; relation_type: string }[];
  price_lines?: { label: string; price: number; min_quantity: number }[];
  suppliers?: {
    supplier_id: number;
    quantity?: number | null;
    unit_id?: number | null;
    purchase_price?: number | null;
    lead_time_days?: number | null;
    is_primary?: boolean;
  }[];
};

/** Brouillon d'attribut manipulé par l'éditeur du formulaire produit. */
export interface ProductAttributeDraft {
  propertyId: number | null;
  name: string;
  values: string[];
}

/** Taxe liée à un produit (vente ou achat). */
export interface ProductTaxLine {
  id: number;
  tax_id: number;
  tax_type: "sale" | "purchase" | string;
}

/** Produit lié (optionnel, accessoire, alternative). */
export interface ProductRelatedLine {
  id: number;
  related_product_id: number;
  related_name?: string | null;
  relation_type: string;
}

/** Ligne de liste de prix du produit. */
export interface ProductPriceLine {
  id: number;
  label: string;
  price: number;
  min_quantity: number;
  position: number;
}

/** Fournisseur du produit. */
export interface ProductSupplierLine {
  id: number;
  supplier_id: number;
  quantity: number | null;
  unit_id: number | null;
  purchase_price: number | null;
  lead_time_days: number | null;
  is_primary: boolean;
  is_active: boolean;
}

/** Taxe configurée (référentiel comptable). */
export interface TaxItem {
  id: number;
  name: string;
  code: string | null;
  rate: number;
  is_default?: boolean;
  is_active?: boolean;
}

// Sales types
export interface QuoteLine {
  id: number;
  quote_id: number;
  product_id: number | null;
  variant_id: number | null;
  variant_name: string | null;
  /** Titre de la section du document. */
  section_name?: string | null;
  description: string | null;
  quantity: number;
  unit: string | null;
  sell_by_length: boolean;
  unit_price: number;
  discount_percent: number;
  total_length: number;
  subtotal: number;
  cuts: QuoteCut[];
}

export interface QuoteCut {
  id: number;
  quantity: number;
  length: number;
  unit_price: number | null;
  total_length: number;
  subtotal: number;
}

export interface Quote {
  id: number;
  reference: string;
  partner_id: number;
  site_id: number | null;
  /** Adresse de facturation imprimée sur le document (instantané). */
  billing_address?: string | null;
  salesperson_id?: number | null;
  status: string;
  quote_date: string;
  valid_until: string | null;
  currency_code: string;
  amount_untaxed: number;
  discount_amount: number;
  tax_amount: number;
  /** Frais d'expédition forfaitaires — ajoutés après la remise globale. */
  shipping_amount: number;
  /** Expédition offerte : le montant est alors forcé à 0 (« Incluse »). */
  shipping_included: boolean;
  amount_total: number;
  expected_margin: number | null;
  /** Client, renseigné par les listes seulement. */
  partner_name?: string | null;
  partner_phone?: string | null;
  created_at: string;
  notes?: string | null;
  terms?: string | null;
  metadata_json?: {
    payment_term?: string;
    customer_reference?: string;
    tax_percent?: number;
    [key: string]: unknown;
  };
  lines: QuoteLine[];
}

export interface SalesOrder {
  id: number;
  reference: string;
  partner_id: number;
  site_id: number | null;
  /** Adresse de facturation héritée du devis (instantané). */
  billing_address?: string | null;
  notes?: string | null;
  quote_id: number | null;
  fulfillment_mode: string;
  status: string;
  order_date: string;
  currency_code: string;
  amount_untaxed: number;
  tax_amount: number;
  shipping_amount: number;
  amount_total: number;
  paid_amount: number;
  /** Client, renseigné par les listes seulement. */
  partner_name?: string | null;
  partner_phone?: string | null;
  /** Montant déjà porté par des factures non annulées (listes seulement). */
  invoiced_total?: number | null;
  created_at: string;
  lines: OrderLine[];
}

export interface OrderLine {
  id: number;
  order_id: number;
  product_id: number | null;
  variant_id: number | null;
  variant_name: string | null;
  /** Titre de la section du document. */
  section_name?: string | null;
  description: string | null;
  quantity_ordered: number;
  quantity_reserved: number;
  quantity_available: number;
  quantity_to_purchase: number;
  quantity_purchased: number;
  quantity_delivered: number;
  sell_by_length: boolean;
  unit_price: number;
  total_length: number;
  subtotal: number;
  remaining_to_supply: number;
  cuts: OrderCut[];
}

export interface OrderCut {
  id: number;
  quantity: number;
  length: number;
  unit_price: number | null;
  total_length: number;
  subtotal: number;
}

// Stock types
export interface Warehouse {
  id: number;
  name: string;
  code: string | null;
  warehouse_type: string;
  is_active: boolean;
  /** Succursale de rattachement ; nulle : commun à toutes. */
  agency_id?: number | null;
  agency_name?: string | null;
}

export interface WarehouseCreate {
  name: string;
  code?: string;
  warehouse_type?: string;
  address?: Record<string, any>;
  agency_id?: number | null;
}

export interface StockLevel {
  id: number;
  warehouse_id: number;
  product_id: number;
  quantity_on_hand: number;
  quantity_reserved: number;
  quantity_incoming: number;
  available: number;
  /** Libellés enrichis par `/stock/levels` (lot L1). */
  product_name?: string | null;
  product_reference?: string | null;
  warehouse_name?: string | null;
}

export interface StockMovement {
  id: number;
  movement_type: string;
  warehouse_id: number;
  target_warehouse_id: number | null;
  product_id: number;
  quantity: number;
  unit_cost: number | null;
  created_at: string;
}

export interface MovementCreate {
  movement_type: string;
  warehouse_id: number;
  target_warehouse_id?: number;
  product_id: number;
  quantity: number;
  unit_cost?: number;
  reference_document?: string;
  reference_id?: number;
  notes?: string;
}

// Dashboard types
export interface DashboardStats {
  total_quotes: number;
  total_orders: number;
  total_products: number;
  total_partners: number;
  total_stock_value: number;
  revenue_today: number;
  revenue_month: number;
  pending_deliveries: number;
  orders_in_production: number;
}

// CRM types
export interface Contact {
  id: number;
  partner_id: number;
  first_name: string;
  last_name: string;
  phone: string | null;
  email: string | null;
  job_title: string | null;
  is_primary: boolean;
  full_name: string;
  company_id: number;
}

export interface PartnerAddress {
  id: number;
  partner_id: number;
  address_type: string;
  label: string | null;
  line_1: string | null;
  line_2: string | null;
  city: string | null;
  state: string | null;
  postal_code: string | null;
  country: string;
  latitude: number | null;
  longitude: number | null;
  is_primary: boolean;
  company_id: number;
}

export interface Partner {
  id: number;
  company_id: number;
  name: string;
  code: string | null;
  role: string;
  entity_type: string;
  gender: string;
  phone: string | null;
  email: string | null;
  website: string | null;
  tax_number: string | null;
  registration_number: string | null;
  credit_limit: number | null;
  payment_terms_days: number | null;
  default_discount: number | null;
  /** Comptes auxiliaires : compte collectif + numéro (4111001, 4011001). */
  customer_account?: string | null;
  supplier_account?: string | null;
  /** « Autre tiers » (`role: "other"`) : sa nature et son compte (4711001). */
  other_type?: string | null;
  other_account?: string | null;
  /** Délai d'approvisionnement habituel d'un fournisseur, en jours. */
  delivery_days?: number | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
  contacts: Contact[];
  addresses: PartnerAddress[];
  /** Socle partagé (D-06) : `null` = fiche du groupe, visible de tous les sites. */
  agency_id?: number | null;
  /** Identifiant de la fiche du socle dont celle-ci est la version locale. */
  override_of_id?: number | null;
}

export interface PartnerCreate {
  name: string;
  code?: string;
  role?: string;
  entity_type?: string;
  gender?: string;
  phone?: string;
  email?: string;
  website?: string;
  tax_number?: string;
  registration_number?: string;
  credit_limit?: number;
  payment_terms_days?: number;
  default_discount?: number;
  /** Vide : aucun compte (retiré s'il existait). Absent : inchangé. */
  customer_account?: string;
  supplier_account?: string;
  other_type?: string;
  other_account?: string;
  delivery_days?: number;
  contacts?: ContactCreate[];
  addresses?: PartnerAddressCreate[];
}

export interface ContactCreate {
  first_name: string;
  last_name: string;
  phone?: string;
  email?: string;
  job_title?: string;
  is_primary?: boolean;
}

export interface PartnerAddressCreate {
  address_type?: string;
  label?: string;
  line_1?: string;
  line_2?: string;
  city?: string;
  state?: string;
  postal_code?: string;
  country?: string;
  latitude?: number;
  longitude?: number;
  is_primary?: boolean;
}

export interface Site {
  id: number;
  partner_id: number;
  company_id: number;
  name: string;
  code: string | null;
  address: Record<string, any>;
  city: string | null;
  region: string | null;
  country: string;
  start_date: string | null;
  end_date: string | null;
  budget: number | null;
  status: string;
  manager_name: string | null;
  manager_phone: string | null;
  description: string | null;
  is_active: boolean;
  created_at: string;
}

export interface SiteCreate {
  name: string;
  code?: string;
  address?: Record<string, any>;
  city?: string;
  region?: string;
  country?: string;
  start_date?: string;
  end_date?: string;
  budget?: number;
  status?: string;
  manager_name?: string;
  manager_phone?: string;
  description?: string;
}

// Sales create types
export interface QuoteCreate {
  partner_id: number;
  site_id?: number | null;
  /** Adresse de facturation imprimée sur le devis (à défaut, celle du client). */
  billing_address?: string | null;
  /** Contact commercial — choisi par admin/manager, sinon = créateur. */
  salesperson_id?: number | null;
  quote_date?: string;
  valid_until?: string | null;
  currency_code?: string;
  notes?: string | null;
  terms?: string | null;
  discount_amount?: number;
  tax_percent?: number;
  /** Frais d'expédition forfaitaires (jamais remisés). */
  shipping_amount?: number;
  /** Expédition incluse (port offert) — force `shipping_amount` à 0. */
  shipping_included?: boolean;
  payment_term?: string | null;
  customer_reference?: string | null;
  lines: QuoteLineCreate[];
}

export interface QuoteLineCreate {
  product_id?: number;
  variant_id?: number | null;
  description?: string;
  quantity?: number;
  unit?: string;
  sell_by_length?: boolean;
  unit_price?: number;
  discount_percent?: number;
  cuts?: QuoteCutCreate[];
}

export interface QuoteCutCreate {
  quantity?: number;
  length: number;
  unit_price?: number;
}

export interface QuoteUpdate {
  partner_id?: number;
  site_id?: number | null;
  billing_address?: string | null;
  salesperson_id?: number | null;
  quote_date?: string;
  valid_until?: string | null;
  currency_code?: string;
  notes?: string | null;
  terms?: string | null;
  discount_amount?: number | null;
  tax_percent?: number | null;
  /** Frais d'expédition forfaitaires (jamais remisés). */
  shipping_amount?: number | null;
  /** Expédition incluse (port offert) — force `shipping_amount` à 0. */
  shipping_included?: boolean | null;
  payment_term?: string | null;
  customer_reference?: string | null;
  status?: string;
  lines?: QuoteLineCreate[];
}

export interface SalesOrderUpdate {
  partner_id?: number;
  site_id?: number | null;
  delivery_date_planned?: string | null;
  currency_code?: string;
  notes?: string | null;
  status?: string;
  lines?: OrderLineCreate[];
}

export interface SalesOrderCreate {
  partner_id: number;
  site_id?: number;
  quote_id?: number;
  fulfillment_mode?: string;
  delivery_date_planned?: string;
  currency_code?: string;
  notes?: string;
  lines: OrderLineCreate[];
}

export interface OrderLineCreate {
  product_id?: number;
  variant_id?: number | null;
  description?: string;
  quantity_ordered?: number;
  unit?: string;
  sell_by_length?: boolean;
  unit_price?: number;
  purchase_price?: number;
  discount_percent?: number;
  cuts?: OrderCutCreate[];
}

export interface OrderCutCreate {
  quantity?: number;
  length: number;
  unit_price?: number;
}

// Catégories — arbre avec modes de vente résolus
export interface CategoryTreeNode {
  id: number;
  name: string;
  code: string | null;
  description: string | null;
  parent_id: number | null;
  sale_mode: string;
  is_active: boolean;
  company_id: number;
  resolved_sale_mode: "unit" | "length" | "dual";
  sells_by_length: boolean;
  children: CategoryTreeNode[];
}
export interface PropertyValue {
  id: number;
  value: string;
  position: number;
}

export interface ProductProperty {
  id: number;
  name: string;
  position: number;
  is_active: boolean;
  values: PropertyValue[];
}

export interface VariantPropertyInfo {
  property_id: number;
  property_name: string;
  value_id: number;
  value: string;
}

export interface ProductVariant {
  id: number;
  product_id: number;
  reference: string | null;
  name_suffix: string;
  selling_price: number | null;
  purchase_price: number | null;
  price_per_meter: number | null;
  is_default: boolean;
  is_active: boolean;
  properties: VariantPropertyInfo[];
}

/** Valeur d'attribut avec son impact tarifaire (écart appliqué au produit). */
export interface AttributeValue {
  id: number;
  value: string;
  price_delta: number;
  price_per_meter_delta: number;
  purchase_price_delta: number;
}

/** Attribut déclaré sur un produit — axe de variation proposé au devis. */
export interface ProductAttribute {
  property_id: number;
  name: string;
  position: number;
  values: AttributeValue[];
}

// ---------------------------------------------------------------------------
// Module Achats
// ---------------------------------------------------------------------------
export interface Supplier {
  id: number;
  company_id: number;
  name: string;
  code: string | null;
  phone: string | null;
  email: string | null;
  website: string | null;
  tax_number: string | null;
  registration_number: string | null;
  payment_terms_days: number | null;
  /** Compte auxiliaire fournisseur (4011001). */
  supplier_account?: string | null;
  is_active: boolean;
  role: string;
  rating: number | null;
  delivery_days: number | null;
  category_ids: number[];
  addresses?: PartnerAddress[];
  created_at: string;
  updated_at: string;
}

export interface SupplierCreate {
  name: string;
  code?: string | null;
  phone?: string | null;
  email?: string | null;
  website?: string | null;
  tax_number?: string | null;
  registration_number?: string | null;
  payment_terms_days?: number | null;
  supplier_account?: string | null;
  is_active?: boolean;
  rating?: number | null;
  delivery_days?: number | null;
  category_ids?: number[];
  addresses?: PartnerAddressCreate[];
}

export type SupplierUpdate = Partial<SupplierCreate>;

export interface SupplierSuggest {
  id: number;
  name: string;
  rating: number | null;
  delivery_days: number | null;
  last_price: number | null;
}

export interface PurchaseRequestLine {
  id: number;
  request_id: number;
  product_id: number | null;
  description: string | null;
  quantity: number;
  unit: string | null;
  estimated_unit_price: number;
  subtotal: number;
}

export interface PurchaseRequest {
  id: number;
  company_id: number;
  number: string;
  requester_id: number | null;
  validator_id: number | null;
  supplier_id: number | null;
  status: string;
  priority: string;
  request_date: string;
  needed_by: string | null;
  submitted_at: string | null;
  validated_at: string | null;
  rejection_reason: string | null;
  estimated_total: number;
  notes: string | null;
  lines: PurchaseRequestLine[];
  created_at: string;
  updated_at: string;
}

export interface PurchaseRequestLineCreate {
  product_id?: number | null;
  description?: string | null;
  quantity?: number;
  unit?: string | null;
  estimated_unit_price?: number;
}

export interface PurchaseRequestCreate {
  supplier_id?: number | null;
  priority?: string;
  request_date?: string | null;
  needed_by?: string | null;
  notes?: string | null;
  lines?: PurchaseRequestLineCreate[];
}

export interface PurchaseRequestUpdate {
  supplier_id?: number | null;
  priority?: string;
  needed_by?: string | null;
  notes?: string | null;
  lines?: PurchaseRequestLineCreate[];
}

export interface PurchaseOrderLine {
  id: number;
  order_id: number;
  product_id: number | null;
  description: string | null;
  quantity: number;
  quantity_received: number;
  unit: string | null;
  unit_price: number;
  tax_rate: number;
  discount_percent: number;
  subtotal: number;
  tax_amount: number;
  total: number;
  quantity_remaining: number;
}

export interface PurchaseOrder {
  id: number;
  company_id: number;
  number: string;
  supplier_id: number | null;
  origin_request_id: number | null;
  origin_quote_id: number | null;
  /** Référence interne du devis d'origine — jamais imprimée. */
  origin_quote_reference: string | null;
  status: string;
  order_date: string;
  expected_date: string | null;
  currency_code: string;
  amount_untaxed: number;
  tax_amount: number;
  amount_total: number;
  payment_terms_days: number | null;
  notes: string | null;
  confirmed_at: string | null;
  cancelled_at: string | null;
  lines: PurchaseOrderLine[];
  created_at: string;
  updated_at: string;
}

export interface PurchaseOrderLineCreate {
  product_id?: number | null;
  description?: string | null;
  quantity?: number;
  unit?: string | null;
  unit_price?: number;
  tax_rate?: number;
  discount_percent?: number;
}

export interface PurchaseOrderCreate {
  supplier_id: number;
  origin_request_id?: number | null;
  order_date?: string | null;
  expected_date?: string | null;
  currency_code?: string;
  payment_terms_days?: number | null;
  tax_percent?: number;
  notes?: string | null;
  lines?: PurchaseOrderLineCreate[];
}

export interface PurchaseReceptionLine {
  id: number;
  reception_id: number;
  order_line_id: number | null;
  product_id: number | null;
  description: string | null;
  quantity: number;
  unit_cost: number | null;
}

export interface PurchaseReception {
  id: number;
  company_id: number;
  number: string;
  order_id: number;
  warehouse_id: number;
  status: string;
  reception_date: string;
  validated_at: string | null;
  received_by: number | null;
  notes: string | null;
  lines: PurchaseReceptionLine[];
  created_at: string;
  updated_at: string;
}


export interface PurchaseReceptionLineCreate {
  order_line_id?: number | null;
  product_id?: number | null;
  description?: string | null;
  quantity?: number;
  unit_cost?: number | null;
}

export interface PurchaseReceptionCreate {
  order_id: number;
  warehouse_id: number;
  reception_date?: string | null;
  notes?: string | null;
  lines?: PurchaseReceptionLineCreate[];
}

export interface SupplierInvoiceLine {
  id: number;
  invoice_id: number;
  order_line_id: number | null;
  product_id: number | null;
  description: string | null;
  quantity: number;
  unit_price: number;
  tax_rate: number;
  subtotal: number;
  tax_amount: number;
}

export interface SupplierPayment {
  id: number;
  supplier_invoice_id: number;
  reference: string;
  amount: number;
  payment_date: string | null;
  treasury: string | null;
  treasury_account: string | null;
  journal_code: string | null;
  created_at: string;
}

export interface SupplierInvoice {
  id: number;
  company_id: number;
  reference: string;
  supplier_invoice_number: string | null;
  supplier_id: number;
  order_id: number | null;
  reception_id: number | null;
  status: string;
  invoice_date: string;
  due_date: string | null;
  currency_code: string;
  amount_untaxed: number;
  tax_amount: number;
  amount_total: number;
  paid_amount: number;
  amount_due: number;
  matching_status: string | null;
  matching_details: Record<string, unknown> | null;
  posted_at: string | null;
  notes: string | null;
  lines: SupplierInvoiceLine[];
  payments: SupplierPayment[];
  created_at: string;
  updated_at: string;
}

export interface SupplierInvoiceLineCreate {
  order_line_id?: number | null;
  product_id?: number | null;
  description?: string | null;
  quantity?: number;
  unit_price?: number;
  tax_rate?: number;
}

export interface SupplierInvoiceCreate {
  supplier_id: number;
  supplier_invoice_number?: string | null;
  order_id?: number | null;
  reception_id?: number | null;
  invoice_date?: string | null;
  due_date?: string | null;
  currency_code?: string;
  notes?: string | null;
  lines?: SupplierInvoiceLineCreate[];
}

export interface SupplierInvoicePay {
  amount: number;
  payment_date?: string | null;
  method?: string;
}

/**
 * Achat de quincaillerie saisi depuis le PoS (PRD US5).
 * Le montant est TTC ; la facture fournisseur est créée, comptabilisée et
 * réglée sur la caisse du point de vente.
 */
export interface PosPurchaseCreate {
  supplier_id: number;
  label: string;
  amount_total: number;
  tax_rate?: number;
  purchase_date?: string | null;
  supplier_invoice_number?: string | null;
  notes?: string | null;
  paid?: boolean;
  payment_method?: "cash" | "bank_transfer" | "check" | "mobile_money";
  treasury_account?: string | null;
  journal_code?: string | null;
}

export interface MatchingLineDetail {
  product_id?: number | null;
  description?: string | null;
  ordered_qty?: number;
  received_qty?: number;
  invoiced_qty?: number;
  po_unit_price?: number | null;
  invoice_unit_price?: number | null;
  issues?: string[];
}

export interface MatchingResult {
  status: string;
  lines?: MatchingLineDetail[];
  ordered_total?: number | null;
  invoiced_total?: number | null;
}

// --- Avoirs / notes de crédit (comptabilité) ---
export interface CreditNote {
  id: number;
  company_id: number;
  reference: string;
  original_invoice_id: number | null;
  partner_id: number | null;
  type: "customer" | "supplier";
  amount_untaxed: number;
  tax_amount: number;
  amount_total: number;
  currency_code: string;
  status: "draft" | "issued" | "applied";
  credit_date: string;
  reason: string | null;
  notes: string | null;
  journal_entry_id: number | null;
  amount_due: number;
}

export interface CreditNoteCreate {
  original_invoice_id?: number | null;
  partner_id?: number | null;
  type: "customer" | "supplier";
  amount_untaxed?: number;
  tax_amount?: number;
  amount_total?: number;
  currency_code?: string;
  credit_date?: string | null;
  reason?: string | null;
  notes?: string | null;
}

export interface CreditNoteIssue {
  credit_date?: string | null;
  notes?: string | null;
}

export interface CreditNoteApply {
  invoice_id: number;
  amount_to_apply?: number | null;
}

// ========================================================================
// Point de Vente — Sessions de caisse (PRD "Improvements module PoS")
// ========================================================================

export interface PosSession {
  id: number;
  reference: string;
  status: "open" | "closing" | "closed";
  closing_hour: number;
  accounting_write_up_hour: number;
  initial_balance: number;
  closing_balance: number | null;
  opened_at: string;
  closed_at: string | null;
  opened_by_id: number | null;
  closed_by_id: number | null;
  company_id: number;
  notes: string | null;
}

export interface PosSessionCreate {
  initial_balance: number;
  notes?: string | null;
}

export interface PosSessionClose {
  closing_balance: number;
  notes?: string | null;
}

export interface PosSessionsPage {
  items: PosSession[];
  total: number;
  skip: number;
  limit: number;
  has_more: boolean;
}

// ========================================================================
// Point de Vente — Rapport de clôture de session (PRD §4.1.2 §4)
// ========================================================================

export interface PosSessionSaleLine {
  order_reference: string;
  created_at: string;
  partner_name: string | null;
  amount_total: number;
}

export interface PosSessionCloseReport {
  session_id: number;
  reference: string;
  status: string;
  opened_at: string;
  closed_at: string | null;
  initial_balance: number;
  closing_balance: number | null;
  sales_count: number;
  sales_total: number;
  cash_sales_total: number; // part des ventes encaissée en espèces
  fund_movements_total: number; // net des dépôts/retraits manuels
  theoretical_balance: number; // initial_balance + cash_sales_total + fund_movements_total
  variance: number | null; // closing_balance - theoretical_balance
  sales: PosSessionSaleLine[];
}


// ========================================================================
// Point de Vente — Journal des mouvements de fonds manuels (PRD §4.1.2 §5)
// ========================================================================

export interface PosFundMovement {
  id: number;
  session_id: number;
  movement_type: "deposit" | "withdrawal";
  amount: number;
  label: string;
  reference: string | null;
  created_at: string;
  created_by: number | null;
  company_id: number;
  notes: string | null;
}

export interface PosFundMovementCreate {
  session_id: number;
  movement_type: "deposit" | "withdrawal";
  amount: number;
  label: string;
  reference?: string | null;
  notes?: string | null;
}

export interface PosFundMovementsPage {
  items: PosFundMovement[];
  total: number;
  skip: number;
  limit: number;
  has_more: boolean;
}

// ========================================================================
// Point de Vente — Réglages du PoS (PRD §4.2.2.6)
// ========================================================================

export interface PosSettings {
  /** Heure de clôture automatique des sessions de caisse (0–23). */
  closing_hour: number;
  /** Heure-valeur de l'écriture comptable des ventes (0–23). */
  accounting_write_up_hour: number;
  /** URL publique imprimée dans le QR code des tickets de caisse. */
  ticket_url: string;
}

/** Mise à jour partielle : seuls les champs fournis sont enregistrés. */
export type PosSettingsUpdate = Partial<PosSettings>;

// ========================================================================
// Trésorerie — comptes, relevés bancaires et rapprochement (Phase 2 PRD)
// (backend : app/modules/finance — routes /finance/treasury/*)
// ========================================================================

/** Compte de trésorerie (banque, caisse, mobile money). */
export interface TreasuryAccount {
  id: number;
  company_id: number;
  /** Code interne court (ex. `BQ1`, `CAI1`, `OM1`). */
  code: string;
  name: string;
  /** Compte du plan comptable OHADA rattaché (521 banque, 571 caisse...). */
  account_code: string;
  bank_name: string | null;
  account_number: string | null;
  currency: string;
  is_active: boolean;
}

export interface TreasuryAccountCreate {
  code: string;
  name: string;
  account_code: string;
  bank_name?: string | null;
  account_number?: string | null;
  currency?: string;
  is_active?: boolean;
}

/** Mise à jour partielle : seuls les champs fournis sont enregistrés. */
export type TreasuryAccountUpdate = Partial<TreasuryAccountCreate>;

/** Ligne de relevé — montant signé : positif = encaissement, négatif = décaissement. */
export interface BankStatementLine {
  id: number;
  statement_id: number;
  line_date: string;
  label: string;
  amount: number;
  /** Ligne du journal rapprochée (`null` = non rapprochée). */
  entry_line_id: number | null;
  reconciled_at: string | null;
}

/** Relevé bancaire / état de caisse. */
export interface BankStatement {
  id: number;
  company_id: number;
  account_id: number;
  label: string;
  statement_date: string;
  opening_balance: number;
  closing_balance: number;
  /** `open` | `closed` — un relevé clôturé est verrouillé. */
  status: string;
  lines: BankStatementLine[];
}

export interface BankStatementCreate {
  label: string;
  statement_date: string;
  opening_balance?: number;
  closing_balance?: number;
}

export interface BankStatementLineCreate {
  line_date: string;
  label: string;
  /** Positif = encaissement, négatif = décaissement. */
  amount: number;
}

/** Résultat d'un rapprochement (manuel ou automatique). */
export interface ReconcileResult {
  matched: number;
  unmatched: number;
  message: string;
}

/** Ligne d'écriture de trésorerie non rapprochée. */
export interface UnreconciledEntryLine {
  entry_line_id: number;
  entry_id: number;
  reference: string;
  entry_date: string;
  label: string | null;
  amount: number;
}

/** État de rapprochement d'un compte de trésorerie. */
export interface ReconciliationReport {
  account_id: number;
  account_code: string;
  /** Solde du compte comptable (écritures publiées). */
  accounting_balance: number;
  /** Solde de clôture du dernier relevé saisi. */
  statement_balance: number;
  /** Cumul des lignes de relevé déjà rapprochées. */
  reconciled_amount: number;
  unreconciled_lines: BankStatementLine[];
  unreconciled_entry_lines: UnreconciledEntryLine[];
}

// ========================================================================
// Immobilisations et amortissements (Phase 2 PRD comptable)
// (backend : app/modules/accounting — routes /accounting/fixed-assets/*)
// ========================================================================

/** Échéance du plan d'amortissement d'une immobilisation. */
export interface Depreciation {
  id: number;
  asset_id: number;
  period_index: number;
  period_date: string;
  /** Valeur nette comptable au début de la période. */
  opening_value: number;
  /** Dotation de la période. */
  amount: number;
  /** Cumul des dotations après cette période. */
  accumulated: number;
  /** Valeur nette comptable après cette période. */
  net_value: number;
  /** `planned` (à comptabiliser) | `posted` (comptabilisée). */
  status: "planned" | "posted";
  journal_entry_id: number | null;
  posted_at: string | null;
}

/** Immobilisation amortissable, avec son plan d'amortissement. */
export interface FixedAsset {
  id: number;
  company_id: number;
  code: string;
  name: string;
  /** incorporeal | land | building | equipment | financial | other */
  category: string;
  /** Compte d'immobilisation (ex. 245). */
  asset_account: string;
  /** Compte d'amortissement cumulé (ex. 284). */
  depreciation_account: string;
  /** Compte de dotation (681 exploitation, 686 financier). */
  expense_account: string;
  journal_code: string;
  acquisition_date: string;
  in_service_date: string;
  acquisition_cost: number;
  residual_value: number;
  useful_life_years: number;
  method: "linear" | "declining";
  periodicity: "annual" | "monthly";
  status: "draft" | "active" | "disposed";
  disposal_date: string | null;
  notes: string | null;
  depreciations: Depreciation[];
}

export interface FixedAssetCreate {
  code: string;
  name: string;
  category?: string;
  asset_account: string;
  /** Vide = déduit du compte d'immobilisation (245 → 284). */
  depreciation_account?: string;
  expense_account?: string;
  journal_code?: string;
  acquisition_date: string;
  in_service_date?: string;
  acquisition_cost: number;
  residual_value?: number;
  useful_life_years: number;
  method?: "linear" | "declining";
  periodicity?: "annual" | "monthly";
  notes?: string | null;
}

export type FixedAssetUpdate = Partial<FixedAssetCreate> & {
  status?: "draft" | "active" | "disposed";
  disposal_date?: string | null;
};

/** Synthèse comptable d'une immobilisation (bandeau de la fiche). */
export interface FixedAssetSummary {
  asset_id: number;
  code: string;
  name: string;
  acquisition_cost: number;
  residual_value: number;
  depreciable_base: number;
  accumulated: number;
  net_value: number;
  posted_count: number;
  periods_count: number;
  remaining_to_post: number;
  next_amount: number | null;
  next_period_date: string | null;
}

/** Résultat de la comptabilisation des dotations échues. */
export interface DepreciationRunResult {
  asset_id: number;
  posted: number;
  skipped: number;
  total_amount: number;
  references: string[];
  message: string;
}

// ========================================================================
// TVA déclarative (Phase 2 PRD comptable)
// (backend : app/modules/accounting — routes /accounting/vat-returns/*)
// ========================================================================

/** TVA d'un compte du plan sur la période déclarée. */
export interface VATLine {
  id: number;
  account_code: string;
  account_name: string;
  /** `collected` (TVA facturée) | `deductible` (TVA récupérable). */
  kind: "collected" | "deductible";
  /** Montant de TVA, toujours positif (le sens est porté par `kind`). */
  amount: number;
  /** Nombre de lignes d'écriture contribuant au montant. */
  entry_count: number;
}

/** Déclaration de TVA d'une période. */
export interface VATReturn {
  id: number;
  company_id: number;
  reference: string;
  label: string;
  period_start: string;
  period_end: string;
  /** `draft` | `submitted` | `paid` */
  status: "draft" | "submitted" | "paid";
  collected_amount: number;
  deductible_amount: number;
  /** TVA à payer (0 si la période dégage un crédit). */
  net_due: number;
  /** Crédit de TVA reportable (0 si la période est à payer). */
  credit_carry: number;
  counterpart_account: string;
  payment_account: string;
  journal_code: string;
  journal_entry_id: number | null;
  payment_entry_id: number | null;
  submitted_at: string | null;
  paid_at: string | null;
  notes: string | null;
  lines: VATLine[];
}

export interface VATReturnCreate {
  period_start: string;
  period_end: string;
  label?: string | null;
  counterpart_account?: string;
  payment_account?: string;
  journal_code?: string;
  notes?: string | null;
}

export interface VATPayRequest {
  payment_date?: string | null;
  amount?: number | null;
}

/** Aperçu non enregistré d'une déclaration. */
export interface VATPreview {
  period_start: string;
  period_end: string;
  label: string;
  collected_amount: number;
  deductible_amount: number;
  net_due: number;
  credit_carry: number;
  lines: VATLine[];
}


// ------------------------------------------------------------------ #
// Paie (Payroll)
// ------------------------------------------------------------------ #
export interface PayrollEmployee {
  id: number;
  reference: string;
  first_name: string;
  last_name: string;
  full_name?: string | null;
  gender?: string | null;
  birth_date?: string | null;
  marital_status?: string | null;
  dependents?: number | null;
  tax_parts?: number | null;
  job_title?: string | null;
  department?: string | null;
  hire_date?: string | null;
  end_date?: string | null;
  phone?: string | null;
  email?: string | null;
  address?: string | null;
  cnps_number?: string | null;
  tax_id?: string | null;
  id_number?: string | null;
  is_expatriate?: boolean;
  cmu_number?: string | null;
  cmu_spouse_covered?: boolean;
  bank_name?: string | null;
  bank_account?: string | null;
  payment_method?: string | null;
  notes?: string | null;
  status: string;
  deletion_request?: PayrollEmployeeDeletionRequest | null;
}

export interface PayrollEmployeeUpdate {
  reference?: string;
  first_name?: string;
  last_name?: string;
  gender?: string | null;
  birth_date?: string | null;
  marital_status?: string | null;
  dependents?: number | null;
  tax_parts?: number | null;
  job_title?: string | null;
  department?: string | null;
  hire_date?: string | null;
  end_date?: string | null;
  phone?: string | null;
  email?: string | null;
  address?: string | null;
  cnps_number?: string | null;
  tax_id?: string | null;
  id_number?: string | null;
  is_expatriate?: boolean;
  cmu_number?: string | null;
  cmu_spouse_covered?: boolean;
  bank_name?: string | null;
  bank_account?: string | null;
  payment_method?: string | null;
  partner_id?: number | null;
  notes?: string | null;
}

export interface PayrollEmployeeDeletionRequest {
  id: number;
  employee_id: number | null;
  employee_reference: string;
  employee_name: string;
  reason: string | null;
  status: "pending" | "approved" | "rejected" | "cancelled" | string;
  requested_by: number | null;
  requested_by_name: string | null;
  requested_at: string;
  admin_approved_by: number | null;
  admin_approved_by_name: string | null;
  admin_approved_at: string | null;
  manager_approved_by: number | null;
  manager_approved_by_name: string | null;
  manager_approved_at: string | null;
  superadmin_approved_by: number | null;
  superadmin_approved_by_name: string | null;
  superadmin_approved_at: string | null;
  rejected_by: number | null;
  rejected_by_name: string | null;
  rejected_at: string | null;
  rejection_reason: string | null;
  next_step: "admin" | "manager" | "superadmin" | null;
  approvals_count: number;
}

export interface PayrollContractInline {
  structure_id: number | null;
  date_start?: string | null;
  job_title?: string | null;
  wage: number;
  wage_type?: string;
  work_rate?: number;
}

export interface PayrollEmployeeCreate {
  /** Optionnel : généré automatiquement (séquence « employee ») si absent. */
  reference?: string;
  first_name: string;
  last_name: string;
  gender?: string;
  marital_status?: string;
  dependents?: number;
  tax_parts?: number | null;
  job_title?: string;
  hire_date?: string;
  phone?: string;
  email?: string;
  cnps_number?: string;
  tax_id?: string;
  is_expatriate?: boolean;
  cmu_number?: string;
  cmu_spouse_covered?: boolean;
  contract?: PayrollContractInline | null;
}

export interface PayrollStructure {
  id: number;
  name: string;
  code: string;
  country: string;
  is_default: boolean;
  is_active: boolean;
}

export interface PayrollContract {
  id: number;
  reference: string;
  employee_id: number;
  structure_id: number;
  date_start?: string | null;
  date_end?: string | null;
  job_title?: string | null;
  wage: number;
  wage_type: string;
  work_rate: number;
  currency_code: string;
  state: string;
}

export interface PayrollPayslip {
  id: number;
  number: string;
  run_id: number | null;
  period_id: number | null;
  employee_id: number;
  /** Renseigné par la liste des bulletins. */
  employee_name?: string | null;
  contract_id: number | null;
  structure_id: number | null;
  parameter_set_id?: number | null;
  date_from: string;
  date_to: string;
  payment_date?: string | null;
  state: string;
  gross: number;
  total_deductions: number;
  net_wage: number;
  employer_cost: number;
  entry_id: number | null;
}

export interface PayrollPeriod {
  id: number;
  name: string;
  date_start: string;
  date_end: string;
  payment_date: string | null;
  state: string;
  /** Lot de la période, absent tant qu'il n'est pas généré. */
  run?: PayrollRunSummary | null;
}

export interface PayrollRunSummary {
  id: number;
  reference: string;
  state: string;
  payslip_count: number;
  total_net: number;
}

export interface PayrollRun {
  id: number;
  period_id: number;
  reference: string;
  state: string;
  total_net: number;
}

export interface PayrollItsBracket {
  up_to: number | null;
  rate: number;
}

export interface PayrollSettings {
  currency: string;
  smig: number;
  cnps_salary_rate?: number;
  cnps_employer_rate?: number;
  cnps_ceiling_multiple?: number;
  cnps_ret_sal_rate?: number;
  cnps_ret_pat_rate?: number;
  cnps_pf_rate?: number;
  cnps_maternity_rate?: number;
  cnps_at_rate?: number;
  cnps_retirement_ceiling?: number;
  cnps_other_ceiling?: number;
  cnps_floor?: number;
  cmu_rate_per_person?: number;
  cmu_employer_share?: number;
  cmu_employee_share?: number;
  cmu_max_children?: number;
  ricf_per_half_part: number;
  max_tax_parts?: number;
  transport_exempt: number;
  contribution_nationale_rate?: number;
  apprenticeship_tax_rate?: number;
  training_tax_rate?: number;
  employer_contribution_expat_rate?: number;
  its_brackets: PayrollItsBracket[];
  declaration_due_days?: Record<string, number>;
  accounts?: Record<string, string>;
  _meta?: {
    id?: number;
    code?: string;
    name?: string;
    version?: number;
    status?: string;
    effective_from?: string;
    effective_to?: string | null;
    source?: string;
  };
}

export interface CnpsDeclaration {
  period: PayrollPeriod & { id: number };
  employee_count: number;
  base: number;
  employee_total: number;
  employer_total: number;
  grand_total: number;
  registers: {
    code: string;
    name: string;
    employee: number;
    employer: number;
    total: number;
    branches?: {
      code: string;
      employee: number;
      employer: number;
      total: number;
    }[];
  }[];
}

export interface ItsDeclaration {
  period: PayrollPeriod & { id: number };
  employee_count: number;
  total_its: number;
  lines: {
    employee_id: number;
    employee: string;
    cnps_number?: string | null;
    parts: number;
    gross: number;
    its: number;
  }[];
}

export interface CmuDeclaration {
  period: PayrollPeriod & { id: number };
  employee_count: number;
  covered_persons: number;
  employee_total: number;
  employer_total: number;
  grand_total: number;
  lines: {
    employee_id: number;
    employee: string;
    cmu_number?: string | null;
    covered_persons: number;
    employee_share: number;
    employer_share: number;
    total: number;
  }[];
}

export interface FdfpDeclaration {
  period: PayrollPeriod & { id: number };
  employee_count: number;
  base: number;
  apprenticeship_total: number;
  training_total: number;
  grand_total: number;
  lines: {
    employee_id: number;
    employee: string;
    base: number;
    apprenticeship: number;
    training: number;
    total: number;
  }[];
}

export interface DgiDeclaration {
  period: PayrollPeriod & { id: number };
  employee_count: number;
  base: number;
  its: number;
  contribution_nationale: number;
  apprenticeship: number;
  training: number;
  ce_expatriate: number;
  grand_total: number;
  lines: {
    employee_id: number;
    employee: string;
    base: number;
    its: number;
    contribution_nationale: number;
    apprenticeship: number;
    training: number;
    ce_expatriate: number;
    total: number;
  }[];
}

export interface DisaDeclaration {
  year: number;
  employee_count: number;
  totals: {
    gross_annual: number;
    retirement_base: number;
    other_branches_base: number;
  };
  lines: {
    employee_id: number;
    employee: string;
    cnps_number?: string | null;
    birth_year?: number | null;
    hire_date?: string | null;
    departure_date?: string | null;
    salary_type: string;
    months_worked: number;
    days_worked: number;
    gross_annual: number;
    retirement_base: number;
    other_branches_base: number;
    branches: string;
  }[];
}

export interface DascDeclaration {
  year: number;
  employee_count: number;
  total_i_declared: number;
  total_ii_paid: number;
  total_iii_due: number;
  total_iv_regularization: number;
  total_v_balance: number;
  amount_due: number;
  note: string;
  detail: Record<string, number>;
}

export interface State301Declaration {
  year: number;
  threshold: number;
  employee_count: number;
  lines: {
    employee_id: number;
    last_name: string;
    first_name: string;
    job_title?: string | null;
    address?: string | null;
    cnps_number?: string | null;
    period: string;
    children: number;
    gross_before_retirement: number;
    gross_after_retirement: number;
    its_withheld: number;
  }[];
  departed: {
    employee_id: number;
    employee: string;
    departure_date: string;
    salary: number;
    notice_days?: number | null;
    leave_days?: number | null;
    termination_nature: string;
    termination_amount: number;
  }[];
}

export interface ItsRegularization {
  year: number;
  method: string;
  employee_count: number;
  total_withheld: number;
  total_due: number;
  total_adjustment: number;
  lines: {
    employee_id: number;
    employee: string;
    parts: number;
    months: number;
    gross_annual: number;
    its_withheld: number;
    its_due: number;
    adjustment: number;
  }[];
}

export interface PayrollCompliance {
  as_of: string;
  employee_count: number;
  expatriate_count: number;
  open_payslips: number;
  settings_version?: number | null;
  alerts: {
    code: string;
    level: "warning" | "error";
    message: string;
    employees?: string[];
  }[];
  deadlines: {
    code: string;
    label: string;
    due_date: string;
  }[];
}

export interface PayrollDeclarationStatus {
  declaration_type: string;
  period_id: number;
  status: "draft" | "generated" | "filed" | "paid";
  reference?: string | null;
  amount: number;
  employee_count: number;
  generated_at?: string | null;
  filed_at?: string | null;
  paid_at?: string | null;
  notes?: string | null;
  line_count: number;
}

export interface PayrollDeclarationLine {
  id: number;
  employee_id?: number | null;
  line_type: string;
  code?: string | null;
  label?: string | null;
  category?: string | null;
  base: number;
  employee_amount: number;
  employer_amount: number;
  amount: number;
  quantity: number;
  sort_order: number;
  payload?: Record<string, unknown> | null;
}

export interface PayrollDeclarationSnapshot extends PayrollDeclarationStatus {
  lines: PayrollDeclarationLine[];
}

