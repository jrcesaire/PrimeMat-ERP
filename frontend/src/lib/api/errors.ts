/**
 * Mise en forme des erreurs de l'API — logique pure.
 *
 * Le serveur répond de trois façons : un texte, un objet codé
 * (`{ code, message }`) ou, pour une saisie invalide (422), une liste de
 * champs en anglais. Les écrans, eux, n'affichent que du texte.
 */

export interface ReadableError {
  message?: string;
  code?: string;
}

interface ValidationIssue {
  type?: string;
  loc?: Array<string | number>;
  msg?: string;
  ctx?: Record<string, unknown>;
}

const FIELD_LABELS: Record<string, string> = {
  quantity: "Quantité",
  quantity_ordered: "Quantité",
  length: "Longueur",
  unit_price: "Prix unitaire",
  purchase_price: "Prix d'achat",
  discount_percent: "Remise (%)",
  discount_amount: "Remise globale",
  tax_percent: "TVA (%)",
  shipping_amount: "Expédition",
  amount: "Montant",
};

function describeIssue(issue: ValidationIssue): string {
  const loc = issue.loc ?? [];
  const field = String(loc[loc.length - 1] ?? "");
  const label = FIELD_LABELS[field] ?? field;
  const lines = loc.indexOf("lines");
  const row = lines >= 0 ? Number(loc[lines + 1]) : NaN;
  const prefix = Number.isInteger(row) ? `Ligne ${row + 1} — ${label}` : label;

  const ctx = issue.ctx ?? {};
  switch (issue.type) {
    case "greater_than":
      return `${prefix} : doit être supérieur à ${ctx.gt}`;
    case "greater_than_equal":
      return `${prefix} : ne peut pas être inférieur à ${ctx.ge}`;
    case "less_than_equal":
      return `${prefix} : ne peut pas dépasser ${ctx.le}`;
    case "missing":
      return `${prefix} : champ obligatoire`;
    default:
      return `${prefix} : ${issue.msg ?? "valeur invalide"}`;
  }
}

/** Message affichable et code éventuel, quelle que soit la forme de `detail`. */
export function readableDetail(detail: unknown): ReadableError {
  if (typeof detail === "string") return { message: detail };
  if (Array.isArray(detail)) {
    return { message: detail.map((issue) => describeIssue(issue)).join(" ; ") };
  }
  if (detail !== null && typeof detail === "object") {
    const shaped = detail as ReadableError;
    return { message: shaped.message, code: shaped.code };
  }
  return {};
}
