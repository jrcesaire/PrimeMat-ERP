/**
 * Normalisation des numéros — miroir de `backend/app/shared/phone.py`.
 *
 * Le backend reste l'autorité (il refuse un numéro invalide), ce module sert
 * à **prévenir** l'utilisateur avant l'envoi et à afficher un numéro lisible.
 *
 * Spécificité ivoirienne : le zéro initial fait partie du numéro en
 * international (`+225 07 07 07 07 07`), il ne doit donc pas être retiré.
 */

/** Résultat de normalisation. */
export interface PhoneResult {
  value: string | null;
  error: string | null;
}

const SEPARATORS = /[\s\u00a0\u202f().\-/]+/g;
const MIN_DIGITS = 8;
const MAX_DIGITS = 15;

function digitsOf(value: string): string {
  return value.replace(/\D/g, "");
}

/**
 * Normalise un numéro au format E.164 (`+<indicatif><numéro>`).
 *
 * @param raw numéro saisi (formats libres : espaces, points, tirets, `00…`)
 * @param defaultCountry indicatif de l'entreprise (`+225` par défaut)
 */
export function normalizePhone(raw: string | null | undefined, defaultCountry = "+225"): PhoneResult {
  if (raw === null || raw === undefined) {
    return { value: null, error: "Numéro absent" };
  }
  const cleaned = String(raw).replace(SEPARATORS, "").trim();
  if (!cleaned) {
    return { value: null, error: "Numéro absent" };
  }

  const country = digitsOf(defaultCountry);
  if (!country) {
    return { value: null, error: "Indicatif par défaut invalide" };
  }

  let digits: string;
  if (cleaned.startsWith("+")) {
    digits = digitsOf(cleaned);
  } else if (cleaned.startsWith("00")) {
    digits = digitsOf(cleaned.slice(2));
  } else if (cleaned.startsWith("0")) {
    const local = digitsOf(cleaned);
    digits = `${country}${country === "225" ? local : local.replace(/^0+/, "")}`;
  } else if (/^\d+$/.test(cleaned) && cleaned.startsWith(country) && cleaned.length > 9) {
    digits = cleaned;
  } else {
    digits = `${country}${digitsOf(cleaned)}`;
  }

  if (!/^\d+$/.test(digits)) {
    return { value: null, error: "Numéro invalide" };
  }
  if (digits.length < MIN_DIGITS || digits.length > MAX_DIGITS) {
    return { value: null, error: `Numéro invalide : ${digits.length} chiffres` };
  }
  return { value: `+${digits}`, error: null };
}

/**
 * Met en forme un numéro E.164 pour l'affichage.
 *
 * Numéros ivoiriens : `+225 07 07 07 07 07`. Les autres sont renvoyés avec un
 * `+` et sans espace.
 */
export function formatPhoneDisplay(e164: string | null | undefined): string {
  if (!e164) return "";
  const digits = digitsOf(e164);
  if (digits.startsWith("225") && digits.length === 13) {
    const local = digits.slice(3);
    const groups = local.match(/.{1,2}/g) ?? [];
    return `+225 ${groups.join(" ")}`;
  }
  return `+${digits}`;
}
