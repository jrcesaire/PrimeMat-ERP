/**
 * Postes relais : types et textes, sans dépendance à l'écran.
 */
import type { BadgeVariant } from "@/components/ui/badge";

export interface RelayPending {
  label: string;
  queued_at: string;
  /** Motif du refus du serveur : la fiche attend une correction. */
  error: string | null;
}

/** État du poste où tourne cet ERP. */
export type RelayStatus =
  | { relay: false }
  | {
      relay: true;
      online: boolean;
      name: string;
      agency_name: string;
      server_url: string;
      last_contact_at: string | null;
      last_sync_at: string | null;
      last_error: string | null;
      days_offline: number;
      alert: boolean;
      max_days: number;
      pending: RelayPending[];
    };

export type ActiveRelay = Extract<RelayStatus, { relay: true }>;

export interface RelayPost {
  id: number;
  name: string;
  agency_id: number;
  agency_name: string;
  paired_at: string | null;
  last_seen_at: string | null;
  last_sync_at: string | null;
  pending_count: number;
  same_version: boolean;
  revoked_at: string | null;
  conflicts: number;
}

export interface RelayRules {
  alert_days: number[];
  max_days: number;
  sync_minutes: number;
  quote_days: number;
}

export interface RelayConflict {
  id: number;
  relay_name: string;
  table: string;
  record_id: number;
  label: string;
  reason: string;
  created_at: string;
  payload: Record<string, unknown>;
}

/** L'API donne des heures UTC sans fuseau. */
export function parseMoment(iso: string): Date {
  return new Date(/[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : `${iso}Z`);
}

export function formatMoment(iso: string | null, timeZone?: string): string {
  if (!iso) return "Jamais";
  return parseMoment(iso).toLocaleString("fr-FR", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZone,
  });
}

export function pendingLabel(count: number): string {
  if (count === 0) return "Tout est envoyé";
  return count === 1 ? "1 élément à envoyer" : `${count} éléments à envoyer`;
}

/** Pastille de l'en-tête. */
export function relayBadge(status: ActiveRelay): { text: string; variant: BadgeVariant } {
  const refused = status.pending.some((item) => item.error);
  if (status.online) {
    return refused
      ? { text: "En ligne, à corriger", variant: "warning" }
      : { text: "En ligne", variant: "success" };
  }
  const days = status.days_offline;
  const text = days >= 1 ? `Hors ligne, ${days} j` : "Hors ligne";
  return { text, variant: status.alert ? "destructive" : "warning" };
}

/** Message d'alerte quand la coupure dure, sinon `null`. */
export function relayAlert(status: ActiveRelay): string | null {
  if (!status.alert) return null;
  const left = status.max_days - status.days_offline;
  const since = `Sans échange avec le serveur depuis ${status.days_offline} jours.`;
  return left > 0
    ? `${since} Connectez ce poste à internet avant ${left === 1 ? "demain" : `${left} jours`}.`
    : `${since} Connectez ce poste à internet dès que possible.`;
}

export function postState(post: RelayPost): { text: string; variant: BadgeVariant } {
  if (post.revoked_at) return { text: "Révoqué", variant: "destructive" };
  if (!post.paired_at) return { text: "À rattacher", variant: "neutral" };
  if (!post.same_version) return { text: "À mettre à jour", variant: "warning" };
  return { text: "Rattaché", variant: "success" };
}

/** « 3, 7, 12 » → [3, 7, 12] ; `null` si la saisie n'est pas une suite croissante. */
export function parseAlertDays(text: string): number[] | null {
  const days = text.split(/[,;\s]+/).filter(Boolean).map(Number);
  const valid =
    days.length > 0 &&
    days.every((day, i) => Number.isInteger(day) && day > (i === 0 ? 0 : days[i - 1]));
  return valid ? days : null;
}

const PARTY: [string, string][] = [
  ["name", "Nom"],
  ["phone", "Téléphone"],
  ["email", "E-mail"],
  ["city", "Ville"],
];

/** Champs montrés pour chaque type de saisie ; les fiches de tiers par défaut. */
const CONFLICT_FIELDS: Record<string, [string, string][]> = {
  quotes: [["reference", "Devis"], ["notes", "Notes"], ["amount_total", "Total"]],
  sales_orders: [["reference", "Commande"], ["notes", "Notes"], ["amount_total", "Total"]],
  delivery_notes: [["reference", "Bon de livraison"], ["notes", "Notes"]],
  stock_movements: [["product", "Produit"], ["quantity", "Quantité"], ["notes", "Notes"]],
  stock_levels: [
    ["product", "Produit"],
    ["warehouse", "Entrepôt"],
    ["quantity_on_hand", "Stock"],
  ],
};

/** Lignes lisibles d'une saisie écartée, pour la reprendre à la main. */
export function conflictLines(conflict: RelayConflict): { label: string; value: string }[] {
  const { payload } = conflict;
  const lines = (CONFLICT_FIELDS[conflict.table] ?? PARTY)
    .filter(([key]) => payload[key] !== null && payload[key] !== undefined && payload[key] !== "")
    .map(([key, label]) => ({ label, value: String(payload[key]) }));
  const children = payload._children as Record<string, Record<string, unknown>[]> | undefined;
  const articles =
    children?.quote_lines ?? children?.sales_order_lines ?? children?.delivery_lines ?? [];
  for (const line of articles) {
    const quantity = Number(line.quantity ?? line.quantity_ordered);
    lines.push({
      label: String(line.description ?? "Ligne"),
      value: line.unit_price == null ? `${quantity}` : `${quantity} × ${Number(line.unit_price)}`,
    });
  }
  return lines;
}
