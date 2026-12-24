/**
 * Règles d'affichage du module Paie — états, parts fiscales, exercices.
 *
 * Fonctions pures, sans React : elles sont couvertes par `payroll.test.ts`.
 */
import type { Tone } from "@/lib/utils";

export interface StateDisplay {
  label: string;
  tone: Tone;
}

export type StateMap = Record<string, StateDisplay>;

/** Bulletin : `verify` = calculé, en attente de validation. */
export const PAYSLIP_STATES: StateMap = {
  draft: { label: "Brouillon", tone: "neutral" },
  verify: { label: "À valider", tone: "warning" },
  done: { label: "Validé", tone: "info" },
  paid: { label: "Payé", tone: "success" },
  cancelled: { label: "Annulé", tone: "danger" },
};

export const RUN_STATES: StateMap = {
  draft: { label: "À valider", tone: "warning" },
  validated: { label: "Validé, à payer", tone: "info" },
  paid: { label: "Payé", tone: "success" },
  cancelled: { label: "Annulé", tone: "danger" },
};

export const DECLARATION_STATES: StateMap = {
  draft: { label: "Brouillon", tone: "neutral" },
  generated: { label: "Généré", tone: "info" },
  filed: { label: "Déposé", tone: "warning" },
  paid: { label: "Payé", tone: "success" },
};

export const EMPLOYEE_STATES: StateMap = {
  active: { label: "Actif", tone: "success" },
  inactive: { label: "Inactif", tone: "neutral" },
  terminated: { label: "Sorti", tone: "neutral" },
  archived: { label: "Archivé", tone: "warning" },
  deleted: { label: "Supprimé", tone: "danger" },
};

export const PARAMETER_STATES: StateMap = {
  active: { label: "Active", tone: "success" },
  archived: { label: "Archivée", tone: "neutral" },
};

/** Libellé et ton d'un état ; un état inconnu reste lisible, en neutre. */
export function stateDisplay(map: StateMap, state: string): StateDisplay {
  return map[state] ?? { label: state, tone: "neutral" };
}

/**
 * Parts fiscales estimées — miroir de `derive_tax_parts` côté serveur.
 * `maxParts` vient des paramètres de paie (5 par défaut).
 */
export function estimateParts(
  marital: string,
  dependents: number,
  maxParts = 5,
): number {
  const children = Math.max(0, dependents || 0);
  let base = 1;
  if (marital === "married" || marital === "widowed") base = 2;
  else if (children > 0) base = 1.5;
  return Math.min(base + 0.5 * children, maxParts);
}

/** Réduction d'impôt mensuelle : un montant par demi-part au-delà de la première. */
export function estimateRicf(parts: number, perHalfPart: number): number {
  return Math.max(0, parts - 1) * 2 * perHalfPart;
}

/** Exercices proposés : l'année en cours, les 4 précédentes et celles des périodes. */
export function yearOptions(
  periods: { date_end: string }[],
  currentYear: number,
): number[] {
  const years = new Set<number>();
  for (let offset = 0; offset < 5; offset += 1) years.add(currentYear - offset);
  for (const period of periods) {
    const year = Number(period.date_end.slice(0, 4));
    if (year > 0) years.add(year);
  }
  return [...years].sort((a, b) => b - a);
}

/** « janvier 2027 » ; `month` va de 0 à 11. */
export function monthLabel(year: number, month: number): string {
  return new Date(year, month, 1).toLocaleDateString("fr-FR", {
    month: "long",
    year: "numeric",
  });
}

/** Période de paie proposée pour un mois civil. */
export function monthPeriod(year: number, month: number) {
  const prefix = `${year}-${String(month + 1).padStart(2, "0")}`;
  const lastDay = new Date(year, month + 1, 0).getDate();
  return {
    name: `Paie ${monthLabel(year, month)}`,
    date_start: `${prefix}-01`,
    date_end: `${prefix}-${lastDay}`,
    payment_date: "",
  };
}

/** Périodes d'un mois : celles qui s'y terminent (du 26 au 25, par exemple). */
export function periodsOfMonth<T extends { date_end: string }>(
  periods: readonly T[],
  year: number,
  month: number,
): T[] {
  const prefix = `${year}-${String(month + 1).padStart(2, "0")}`;
  return periods.filter((period) => period.date_end.startsWith(prefix));
}

/** Erreur de saisie d'une période, ou `null` si elle est correcte. */
export function periodError(form: {
  name: string;
  date_start: string;
  date_end: string;
}): string | null {
  if (!form.name.trim() || !form.date_start || !form.date_end) {
    return "Nom, début et fin de période sont obligatoires.";
  }
  if (form.date_end < form.date_start) {
    return "La fin de la période doit suivre son début.";
  }
  return null;
}

/** Code d'un élément variable déduit de son libellé : « Prime d'été » → PRIME_D_ETE. */
export function inputCodeFromLabel(label: string): string {
  return label
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toUpperCase()
    .replace(/[^A-Z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");
}
