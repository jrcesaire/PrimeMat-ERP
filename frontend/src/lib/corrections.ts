/**
 * Corrections du superadministrateur — types et phrases, sans React.
 */
import { formatNumber, STATUS_LABELS } from "@/lib/utils";

export type CorrectionAction = "delete" | "reopen";
export type AccountingMode = "reverse" | "erase";

export interface CorrectionType {
  key: string;
  label: string;
  group: string;
  can_edit: boolean;
  /** La suppression défait des écritures ou du stock. */
  accounting: boolean;
}

export interface CorrectionField {
  name: string;
  label: string;
  value: string | number | boolean | null;
  kind: "text" | "number" | "date" | "boolean";
  required: boolean;
}

export interface CorrectionRecord {
  id: number;
  reference: string;
  partner: string | null;
  status: string | null;
  amount: number | null;
  date: string | null;
  can_reopen: boolean;
  href: string | null;
  fields: CorrectionField[];
}

export interface CorrectionPiece {
  type: string;
  label: string;
  id: number;
  reference: string;
}

export interface CorrectionReport {
  removed: CorrectionPiece[];
  kept: CorrectionPiece[];
  entries: { reference: string; action: "reversed" | "erased"; by: string | null; amount: number }[];
  stock: { product: string; warehouse: string; quantity: number; on_hand: number }[];
  notes: string[];
}

export interface CorrectionTrace {
  id: number;
  action: "deleted" | "reopened" | "edited";
  label: string;
  reference: string | null;
  user: string | null;
  created_at: string;
  reason: string | null;
  erased: boolean;
  removed: CorrectionPiece[];
}

const EXTRA_STATUS: Record<string, string> = {
  proforma: "Proforma",
  credit: "Avoir",
  returned: "Retourné",
  failed: "Échoué",
  refunded: "Remboursé",
  issued: "Émis",
  applied: "Imputé",
  open: "Ouvert",
  closing: "En clôture",
  closed: "Clôturé",
  active: "Actif",
  inactive: "Inactif",
  terminated: "Sorti",
  archived: "Archivé",
  published: "Publié",
  deleted: "Supprimé",
  verify: "À vérifier",
  generated: "Générée",
  filed: "Déposée",
  inbound: "Entrée",
  outbound: "Sortie",
  transfer: "Transfert",
  adjustment: "Inventaire",
  loss: "Perte",
  damage: "Avarie",
  return: "Retour",
};

export function correctionStatus(status: string | null): string {
  if (!status) return "—";
  return EXTRA_STATUS[status] ?? STATUS_LABELS[status]?.label ?? status;
}

/** Types regroupés par domaine, dans l'ordre reçu. */
export function groupTypes(types: readonly CorrectionType[]): [string, CorrectionType[]][] {
  const groups = new Map<string, CorrectionType[]>();
  for (const type of types) groups.set(type.group, [...(groups.get(type.group) ?? []), type]);
  return [...groups];
}

/** Les conséquences, une phrase par effet. */
export function describeReport(report: CorrectionReport): string[] {
  const pieces = (list: CorrectionPiece[]) =>
    list.map((piece) => `${piece.label.toLowerCase()} ${piece.reference}`).join(", ");
  const lines: string[] = [];
  if (report.removed.length) lines.push(`Supprimé : ${pieces(report.removed)}.`);
  if (report.kept.length) {
    lines.push(`Gardé, sans lien avec la pièce supprimée : ${pieces(report.kept)}.`);
  }
  const entries = (action: string) =>
    report.entries.filter((entry) => entry.action === action).map((entry) => entry.reference);
  const reversed = entries("reversed");
  const erased = entries("erased");
  if (reversed.length) {
    lines.push(`Écritures annulées par une écriture inverse : ${reversed.join(", ")}.`);
  }
  if (erased.length) lines.push(`Écritures effacées du journal : ${erased.join(", ")}.`);
  for (const move of report.stock) {
    lines.push(
      `Stock de ${move.product} (${move.warehouse}) : ${move.quantity > 0 ? "+" : "−"}` +
        `${formatNumber(Math.abs(move.quantity), 2)}, soit ${formatNumber(move.on_hand, 2)}.`,
    );
  }
  return [...lines, ...report.notes];
}

/** Effacer les écritures exige un motif et la référence recopiée. */
export function canApply(
  mode: AccountingMode,
  reason: string,
  confirmation: string,
  reference: string,
): boolean {
  return mode === "reverse" || (reason.trim() !== "" && confirmation.trim() === reference.trim());
}
