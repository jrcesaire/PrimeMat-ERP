/**
 * Permissions : regroupement par module, libellés français, matrice.
 *
 * Le serveur renvoie une **liste plate** de `ressource:action`. La console doit
 * en faire une matrice lisible : c'est tout l'objet de ce fichier, volontairement
 * séparé du composant pour être testé sans navigateur.
 *
 * Les libellés sont la seule partie « dupliquée » de l'ERP : ils décrivent les
 * écrans auxquels une permission donne accès. Un décalage éventuel rendrait la
 * prévisualisation imprécise — jamais l'accès lui-même, qui reste décidé par le
 * serveur.
 */

export interface PermissionItem {
  id: number;
  resource: string;
  action: string;
  description?: string | null;
}

/** Ordre d'affichage des colonnes : du plus courant au plus rare. */
export const ACTION_ORDER = [
  "view",
  "view_all",
  "create",
  "edit",
  "delete",
  "confirm",
  "cancel",
  "approve",
  "validate",
  "send",
  "post",
  "pay",
  "close",
  "install",
  "activate",
  "deactivate",
  "admin_all",
] as const;

export const ACTION_LABELS: Record<string, string> = {
  view: "Consulter",
  view_all: "Consulter tous les sites",
  create: "Créer",
  edit: "Modifier",
  delete: "Supprimer",
  confirm: "Confirmer",
  cancel: "Annuler",
  approve: "Approuver",
  validate: "Valider",
  send: "Envoyer",
  post: "Comptabiliser",
  pay: "Régler",
  close: "Clôturer",
  install: "Installer",
  activate: "Activer",
  deactivate: "Désactiver",
  admin_all: "Administrer tous les sites",
};

export const RESOURCE_LABELS: Record<string, string> = {
  admin: "Console d'administration",
  branding: "Identité de la console",
  company: "Entreprise",
  agency: "Établissements",
  user: "Utilisateurs",
  role: "Rôles",
  permission: "Permissions",
  setting: "Paramètres",
  module: "Modules",
  currency: "Devises",
  tax: "Taxes",
  sequence: "Séquences",
  audit_log: "Journal d'audit",
  product: "Produits",
  category: "Catégories",
  unit: "Unités",
  partner: "Tiers (clients et fournisseurs)",
  site: "Chantiers",
  quote: "Devis",
  order: "Commandes clients",
  pos: "Point de vente",
  purchase: "Achats",
  purchase_request: "Demandes d'achat",
  purchase_order: "Bons de commande",
  purchase_reception: "Réceptions",
  purchase_invoice: "Factures fournisseur",
  warehouse: "Entrepôts",
  stock_level: "Niveaux de stock",
  stock_movement: "Mouvements de stock",
  delivery: "Bons de livraison",
  invoice: "Factures",
  payment: "Paiements",
  expense: "Dépenses",
  treasury: "Trésorerie",
  report: "Rapports",
  account: "Plan comptable",
  journal_entry: "Écritures comptables",
  fiscal_year: "Exercices fiscaux",
  employee: "Employés",
  contract: "Contrats",
  payroll_structure: "Structures de paie",
  payroll_period: "Périodes de paie",
  payslip: "Bulletins de paie",
};

/** Module fonctionnel auquel chaque ressource appartient. */
export const RESOURCE_MODULES: Record<string, string> = {
  admin: "administration",
  branding: "administration",
  company: "administration",
  agency: "administration",
  user: "administration",
  role: "administration",
  permission: "administration",
  setting: "administration",
  module: "administration",
  audit_log: "administration",
  product: "catalogue",
  category: "catalogue",
  unit: "catalogue",
  partner: "contacts",
  site: "contacts",
  quote: "ventes",
  order: "ventes",
  pos: "ventes",
  purchase: "achats",
  purchase_request: "achats",
  purchase_order: "achats",
  purchase_reception: "achats",
  purchase_invoice: "achats",
  warehouse: "stock",
  stock_level: "stock",
  stock_movement: "stock",
  delivery: "stock",
  invoice: "facturation",
  payment: "paiements",
  expense: "tresorerie",
  treasury: "tresorerie",
  currency: "tresorerie",
  tax: "tresorerie",
  report: "comptabilite",
  account: "comptabilite",
  journal_entry: "comptabilite",
  fiscal_year: "comptabilite",
  sequence: "comptabilite",
  employee: "paie",
  contract: "paie",
  payroll_structure: "paie",
  payroll_period: "paie",
  payslip: "paie",
};

export const MODULE_ORDER = [
  "administration",
  "catalogue",
  "contacts",
  "ventes",
  "achats",
  "stock",
  "facturation",
  "paiements",
  "tresorerie",
  "comptabilite",
  "paie",
] as const;

export const MODULE_LABELS: Record<string, string> = {
  administration: "Administration",
  catalogue: "Catalogue",
  contacts: "Contacts",
  ventes: "Ventes",
  achats: "Achats",
  stock: "Stock et livraison",
  facturation: "Facturation",
  paiements: "Paiements",
  tresorerie: "Trésorerie, dépenses et taxes",
  comptabilite: "Comptabilité",
  paie: "Paie",
};

/** Libellé lisible d'une ressource (repli : le code brut). */
export function resourceLabel(resource: string): string {
  return RESOURCE_LABELS[resource] ?? resource;
}

/** Libellé lisible d'une action (repli : le code brut). */
export function actionLabel(action: string): string {
  return ACTION_LABELS[action] ?? action;
}

/** « Voir les produits » — pour les infobulles et la prévisualisation. */
export function describePermission(item: PermissionItem): string {
  return `${actionLabel(item.action)} — ${resourceLabel(item.resource).toLowerCase()}`;
}

// --------------------------------------------------------------------------- //
// Matrice module × action
// --------------------------------------------------------------------------- //
export interface MatrixRow {
  resource: string;
  label: string;
  /** Permission par action (`cells.create.id` = identifiant à cocher). */
  cells: Record<string, PermissionItem>;
}

export interface MatrixModule {
  key: string;
  label: string;
  rows: MatrixRow[];
}

export interface Matrix {
  /** Colonnes, dans l'ordre d'affichage. */
  actions: string[];
  modules: MatrixModule[];
}

const UNKNOWN_MODULE = "autre";

/**
 * Transforme la liste plate en matrice groupée.
 *
 * Les actions forment les colonnes : elles sont ordonnées par fréquence d'usage
 * (`ACTION_ORDER`) puis, pour les inconnues, alphabétiquement — une nouvelle
 * action ajoutée côté serveur apparaît donc sans modifier ce fichier.
 */
export function buildMatrix(items: PermissionItem[]): Matrix {
  const byResource = new Map<string, Record<string, PermissionItem>>();
  for (const item of items) {
    const cells = byResource.get(item.resource) ?? {};
    cells[item.action] = item;
    byResource.set(item.resource, cells);
  }

  const present = new Set(items.map((item) => item.action));
  const ordered = ACTION_ORDER.filter((action) => present.has(action));
  const extras = [...present]
    .filter((action) => !(ACTION_ORDER as readonly string[]).includes(action))
    .sort();
  const actions = [...ordered, ...extras];

  const modules = new Map<string, MatrixModule>();
  for (const [resource, cells] of byResource) {
    const moduleKey = RESOURCE_MODULES[resource] ?? UNKNOWN_MODULE;
    const group =
      modules.get(moduleKey) ??
      ({ key: moduleKey, label: MODULE_LABELS[moduleKey] ?? moduleKey, rows: [] } as MatrixModule);
    group.rows.push({ resource, label: resourceLabel(resource), cells });
    modules.set(moduleKey, group);
  }

  const rank = (key: string) => {
    const index = (MODULE_ORDER as readonly string[]).indexOf(key);
    return index === -1 ? Number.MAX_SAFE_INTEGER : index;
  };

  const orderedModules = [...modules.values()].sort(
    (left, right) =>
      rank(left.key) - rank(right.key) || left.label.localeCompare(right.label, "fr"),
  );
  for (const group of orderedModules) {
    group.rows.sort((left, right) => left.label.localeCompare(right.label, "fr"));
  }

  return { actions, modules: orderedModules };
}

/** Identifiants de toutes les permissions d'un module. */
export function moduleIds(group: MatrixModule): number[] {
  return group.rows.flatMap((row) => Object.values(row.cells).map((item) => item.id));
}

/** État d'une case à cocher de module : tout, rien, ou partiel. */
export function moduleState(
  group: MatrixModule,
  selected: ReadonlySet<number>,
): "all" | "none" | "partial" {
  const ids = moduleIds(group);
  if (ids.length === 0) return "none";
  const count = ids.filter((id) => selected.has(id)).length;
  if (count === 0) return "none";
  return count === ids.length ? "all" : "partial";
}

/** Coche ou décoche **toutes** les permissions d'un module. */
export function toggleModule(
  group: MatrixModule,
  selected: ReadonlySet<number>,
  checked: boolean,
): number[] {
  const next = new Set(selected);
  for (const id of moduleIds(group)) {
    if (checked) next.add(id);
    else next.delete(id);
  }
  return [...next].sort((left, right) => left - right);
}

/** Bascule une permission. */
export function togglePermission(
  selected: ReadonlySet<number>,
  permissionId: number,
): number[] {
  const next = new Set(selected);
  if (next.has(permissionId)) next.delete(permissionId);
  else next.add(permissionId);
  return [...next].sort((left, right) => left - right);
}

/** Compteur « X permissions sur Y ». */
export function selectionCount(
  matrix: Matrix,
  selected: ReadonlySet<number>,
): { selected: number; total: number } {
  let total = 0;
  let chosen = 0;
  for (const group of matrix.modules) {
    const ids = moduleIds(group);
    total += ids.length;
    chosen += ids.filter((id) => selected.has(id)).length;
  }
  return { selected: chosen, total };
}

// --------------------------------------------------------------------------- //
// Prévisualisation « ce que ce rôle ouvre »
// --------------------------------------------------------------------------- //
export interface ScreenAccess {
  key: string;
  label: string;
  module: "workspace" | "commercial" | "finance" | "administration";
  /** Permission d'entrée ; absente = écran ouvert à tout compte connecté. */
  permission?: string;
}

/**
 * Écrans de l'application et permission qui les ouvre.
 *
 * **Reflet** de la navigation de l'ERP (sidebar + lanceur d'applications). Cette
 * table n'accorde aucun droit : elle répond à la question « qu'est-ce que ce rôle
 * ouvre ? ». Si la navigation évolue, elle doit suivre — un écart rend la
 * prévisualisation imprécise, jamais l'accès, qui reste décidé par le serveur.
 */
export const SCREEN_ACCESS: ScreenAccess[] = [
  { key: "dashboard", label: "Tableau de bord", module: "workspace" },
  { key: "pos", label: "Point de vente", module: "commercial", permission: "pos:view" },
  { key: "catalogue", label: "Catalogue", module: "commercial", permission: "product:view" },
  { key: "contacts", label: "Contacts", module: "commercial", permission: "partner:view" },
  { key: "quotes", label: "Devis", module: "commercial", permission: "quote:view" },
  { key: "orders", label: "Commandes clients", module: "commercial", permission: "order:view" },
  { key: "stock", label: "Stock", module: "commercial", permission: "stock_level:view" },
  { key: "purchases", label: "Achats", module: "commercial", permission: "purchase:view" },
  { key: "delivery", label: "Livraison", module: "commercial", permission: "delivery:view" },
  { key: "invoicing", label: "Facturation", module: "finance", permission: "invoice:view" },
  { key: "payments", label: "Paiements", module: "finance", permission: "payment:view" },
  { key: "expenses", label: "Dépenses", module: "finance", permission: "expense:view" },
  { key: "treasury", label: "Trésorerie", module: "finance", permission: "treasury:view" },
  { key: "accounting", label: "Comptabilité", module: "finance", permission: "account:view" },
  { key: "payroll", label: "Paie", module: "finance", permission: "payslip:view" },
  { key: "reporting", label: "Reporting", module: "finance", permission: "report:view" },
  {
    key: "console",
    label: "Console d'administration",
    module: "administration",
    permission: "admin:view",
  },
  {
    key: "settings-agencies",
    label: "Paramètres — Établissements",
    module: "administration",
    permission: "admin:view",
  },
  {
    key: "settings-users",
    label: "Paramètres — Utilisateurs",
    module: "administration",
    permission: "admin:view",
  },
  {
    key: "settings-roles",
    label: "Paramètres — Rôles",
    module: "administration",
    permission: "role:view",
  },
];

/**
 * Répartit les écrans entre ceux que le rôle ouvre et les autres.
 *
 * L'ordre de `SCREEN_ACCESS` est conservé : la prévisualisation se lit comme la
 * navigation, pas comme une liste alphabétique.
 */
export function splitScreens(codes: ReadonlySet<string>): {
  opened: ScreenAccess[];
  closed: ScreenAccess[];
} {
  const opened: ScreenAccess[] = [];
  const closed: ScreenAccess[] = [];
  for (const screen of SCREEN_ACCESS) {
    const isOpen = screen.permission ? codes.has(screen.permission) : true;
    (isOpen ? opened : closed).push(screen);
  }
  return { opened, closed };
}


