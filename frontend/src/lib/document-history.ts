/**
 * Historique d'un document : types, valeurs lisibles et regroupement par jour.
 */
import { formatCurrency, formatNumber } from "@/lib/utils";

export type HistoryKind = "quote" | "order" | "delivery" | "invoice" | "payment" | "expense";

const PATHS: Record<HistoryKind, string> = {
  quote: "/sales/quotes",
  order: "/sales/orders",
  delivery: "/delivery/notes",
  invoice: "/invoicing/invoices",
  payment: "/payments/payments",
  expense: "/finance/expenses",
};
export type ValueType = "text" | "date" | "money" | "percent" | "number";
export type HistoryValue = string | number | null | undefined;

export interface HistoryChange {
  label: string;
  type: ValueType;
  old: HistoryValue;
  new: HistoryValue;
}

export interface HistoryLine {
  op: "added" | "removed" | "changed";
  name: string;
  changes: HistoryChange[];
  quantity?: number;
  unit?: string | null;
  unit_price?: number;
}

/** Différences d'une modification. */
export interface HistoryDiff {
  changes: HistoryChange[];
  lines: HistoryLine[];
  /** Les mêmes lignes, dans un autre ordre. */
  reordered: boolean;
}

export interface HistoryEntry extends HistoryDiff {
  id: string;
  at: string;
  author: { name: string | null; kind: "user" | "client" | "system" | "unknown" };
  event: string;
  title: string;
  details: { label: string; type: ValueType; value: HistoryValue }[];
  note: string | null;
  /** Enregistrements réunis dans ce bloc, du plus récent au plus ancien. */
  steps: (HistoryDiff & { at: string })[];
}

export interface DocumentHistory {
  currency: string;
  has_more: boolean;
  entries: HistoryEntry[];
}

export function historyPath(kind: HistoryKind, id: number): string {
  return `${PATHS[kind]}/${id}/history`;
}

/** « 2 350 000 XOF », « 18 % », « 28/12/2026 » ; « vide » si rien n'est saisi. */
export function formatHistoryValue(
  value: HistoryValue,
  type: ValueType,
  currency: string,
): string {
  if (value === null || value === undefined || value === "") return "vide";
  if (type === "date") {
    // Date seule : lue telle quelle, sans décalage de fuseau.
    const [year, month, day] = String(value).split("-");
    return day ? `${day}/${month}/${year}` : String(value);
  }
  if (typeof value === "string") return value;
  if (type === "money") return formatCurrency(value, currency);
  if (type === "percent") return `${formatNumber(value, 2)} %`;
  return formatNumber(value, 3);
}

export function authorLabel({ name, kind }: HistoryEntry["author"]): string {
  if (kind === "client") return name ? `${name} (client, en ligne)` : "Client (en ligne)";
  if (kind === "unknown") return "Auteur non enregistré";
  return name ?? "Système";
}

export function authorInitial(author: HistoryEntry["author"]): string {
  return author.name?.trim().charAt(0).toUpperCase() || (author.kind === "system" ? "S" : "?");
}

export function historyTime(iso: string): string {
  return new Date(iso).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
}

/** Regroupe par jour en gardant l'ordre reçu (plus récent d'abord). */
export function groupByDay(entries: HistoryEntry[]): { day: string; entries: HistoryEntry[] }[] {
  const days: { day: string; entries: HistoryEntry[] }[] = [];
  for (const entry of entries) {
    const day = new Date(entry.at).toLocaleDateString("fr-FR", {
      day: "numeric",
      month: "long",
      year: "numeric",
    });
    const last = days[days.length - 1];
    if (last?.day === day) last.entries.push(entry);
    else days.push({ day, entries: [entry] });
  }
  return days;
}

export function isEmptyDiff(diff: HistoryDiff): boolean {
  return !diff.changes.length && !diff.lines.length && !diff.reordered;
}
