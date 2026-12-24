/**
 * Compte auxiliaire d'un tiers — logique pure.
 *
 * Il se compose du compte collectif suivi du numéro du tiers, sur une longueur
 * fixe : client n° 1 au compte 4111 → 4111001. Le serveur reste juge de la
 * validité et de l'unicité.
 */

/** Longueur d'un compte auxiliaire, identique à celle du serveur. */
export const AUXILIARY_ACCOUNT_LENGTH = 7;

export type PartnerAccountKind = "customer" | "supplier" | "other";

/** Classes de bilan où un « autre tiers » peut avoir son compte. */
export const ACCOUNT_CLASSES: Record<string, string> = {
  "1": "Ressources durables",
  "2": "Actif immobilisé",
  "3": "Stocks",
  "4": "Tiers",
  "5": "Trésorerie",
};

/** Rôles d'un tiers, tels que saisis (deux cases) et tels qu'enregistrés. */
export function partnerRole(isClient: boolean, isSupplier: boolean) {
  if (isClient && isSupplier) return "both";
  return isSupplier ? "supplier" : "client";
}

/** Sépare « 4111001 » en compte collectif et numéro (« 001 »). */
export function splitAuxiliaryAccount(
  account: string | null | undefined,
  roots: readonly string[],
): { root: string; number: string } {
  const value = account ?? "";
  const root =
    [...roots]
      .sort((a, b) => b.length - a.length)
      .find((code) => value.startsWith(code)) ?? roots[0] ?? "";
  return { root, number: value.startsWith(root) ? value.slice(root.length) : "" };
}

/**
 * Recompose le compte en complétant le numéro par des zéros ; vide sans numéro.
 *
 * `null` : le numéro dépasse la place disponible (999 au plus sous 4111).
 */
export function composeAuxiliaryAccount(root: string, number: string): string | null {
  const digits = number.replace(/\D/g, "").replace(/^0+/, "");
  if (!digits) return "";
  const width = AUXILIARY_ACCOUNT_LENGTH - root.length;
  return digits.length > width ? null : `${root}${digits.padStart(width, "0")}`;
}

/** « 4111001 — Client A », ou le nom seul sans compte auxiliaire. */
export function partnerLabel(name: string, account?: string | null): string {
  return account ? `${account} — ${name}` : name;
}
