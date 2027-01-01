/** Nombre de chiffres des comptes : valeurs réglables et exemples affichés. */

/** Bornes identiques à celles du serveur. */
export const ACCOUNT_DIGITS = [6, 7, 8, 9, 10] as const;

/** Un compte du plan se complète par des zéros : 605300 → 6053000. */
export function exampleAccount(digits: number): string {
  return "6053".padEnd(digits, "0");
}

/** Premier compte d'un client sous 4111 : 4111001 sur sept chiffres. */
export function exampleCustomerAccount(digits: number): string {
  return `4111${"1".padStart(digits - 4, "0")}`;
}

/** Nombre de clients possibles sous 4111. */
export function customerCapacity(digits: number): number {
  return 10 ** (digits - 4) - 1;
}
