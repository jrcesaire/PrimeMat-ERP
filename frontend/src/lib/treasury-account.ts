/**
 * Compte de trésorerie — état de formulaire et charge utile d'API.
 *
 * Fonctions pures partagées par la fenêtre de création / modification
 * (`components/treasury/treasury-account-dialog.tsx`) et couvertes par des
 * tests : préremplissage depuis un compte existant, nettoyage des champs
 * (espaces superflus, chaînes vides → `null`, devise en majuscules).
 */
import type { TreasuryAccount, TreasuryAccountCreate } from "./types";

/** Valeurs saisies dans le formulaire (toutes des chaînes). */
export interface TreasuryAccountFormState {
  code: string;
  name: string;
  account_code: string;
  bank_name: string;
  account_number: string;
  currency: string;
  is_active: boolean;
}

/** Formulaire vierge — 521 (banque), complété par le serveur ; devise XOF. */
export const EMPTY_TREASURY_ACCOUNT_FORM: TreasuryAccountFormState = {
  code: "",
  name: "",
  account_code: "521",
  bank_name: "",
  account_number: "",
  currency: "XOF",
  is_active: true,
};

/** Préremplit le formulaire depuis un compte ; `null` → formulaire vierge. */
export function treasuryFormFromAccount(
  account: TreasuryAccount | null | undefined,
): TreasuryAccountFormState {
  if (!account) return { ...EMPTY_TREASURY_ACCOUNT_FORM };
  return {
    code: account.code,
    name: account.name,
    account_code: account.account_code,
    bank_name: account.bank_name ?? "",
    account_number: account.account_number ?? "",
    currency: account.currency,
    is_active: account.is_active,
  };
}

/**
 * Charge utile envoyée à l'API (création comme modification).
 *
 * Les champs texte sont détourés ; un champ facultatif laissé vide part à
 * `null` (et non en chaîne vide, refusée par les contraintes de longueur), et
 * la devise est normalisée en majuscules (ISO 4217).
 */
export function buildTreasuryAccountPayload(
  form: TreasuryAccountFormState,
): TreasuryAccountCreate {
  return {
    code: form.code.trim(),
    name: form.name.trim(),
    account_code: form.account_code.trim(),
    bank_name: form.bank_name.trim() || null,
    account_number: form.account_number.trim() || null,
    currency: (form.currency.trim() || "XOF").toUpperCase(),
  };
}
