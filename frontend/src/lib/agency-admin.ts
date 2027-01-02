/**
 * Administration des établissements — logique pure.
 *
 * Isolée des composants React pour être testable en environnement `node` :
 * conversion d'une fiche en brouillon de formulaire, validation, construction
 * du payload API et calcul des différences d'affectation utilisateurs.
 */
import type { Agency } from "@/lib/types";

/** Champs éditables d'un établissement. `street` et `city` sont stockées dans `address`. */
export interface AgencyDraft {
  name: string;
  code: string;
  short_code: string;
  street: string;
  city: string;
  phone: string;
  email: string;
  is_active: boolean;
}

export const EMPTY_AGENCY_DRAFT: AgencyDraft = {
  name: "",
  code: "",
  short_code: "",
  street: "",
  city: "",
  phone: "",
  email: "",
  is_active: true,
};

export type AgencyDraftErrors = Partial<
  Record<"name" | "code" | "short_code" | "email", string>
>;

/** Adresse JSON → ville affichable (clés `city` ou `ville`). */
function cityOf(address: unknown): string {
  if (!address || typeof address !== "object") return "";
  const record = address as Record<string, unknown>;
  const value = record.city ?? record.ville;
  return typeof value === "string" ? value : "";
}

/** Adresse JSON → rue ou quartier. */
function streetOf(address: unknown): string {
  const value = (address as { street?: unknown } | null | undefined)?.street;
  return typeof value === "string" ? value : "";
}

/** Fiche API → brouillon de formulaire. */
export function agencyToDraft(agency: Agency | null | undefined): AgencyDraft {
  if (!agency) return { ...EMPTY_AGENCY_DRAFT };
  return {
    name: agency.name ?? "",
    code: agency.code ?? "",
    short_code: agency.short_code ?? "",
    street: streetOf(agency.address),
    city: cityOf(agency.address),
    phone: agency.phone ?? "",
    email: agency.email ?? "",
    is_active: agency.is_active !== false,
  };
}

/**
 * Validation côté client — reproduit les contraintes du serveur.
 *
 * Le serveur reste l'arbitre (il vérifie l'unicité du code) ; ces règles
 * évitent un aller-retour inutile pour une saisie manifestement invalide.
 */
export function validateAgencyDraft(draft: AgencyDraft): AgencyDraftErrors {
  const errors: AgencyDraftErrors = {};
  const name = draft.name.trim();
  if (!name) errors.name = "Le nom de l'établissement est obligatoire";
  else if (name.length > 200) errors.name = "200 caractères maximum";

  const code = draft.code.trim();
  if (code && (code.length < 2 || code.length > 20)) {
    errors.code = "Le code doit contenir entre 2 et 20 caractères";
  }

  // D-03 : code établissement de 3 caractères, préfixe de numérotation.
  const shortCode = draft.short_code.trim();
  if (!/^[A-Za-z0-9]{3}$/.test(shortCode)) {
    errors.short_code = "3 caractères alphanumériques (ex. YOP)";
  }

  const email = draft.email.trim();
  if (email && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
    errors.email = "Adresse e-mail invalide";
  }
  return errors;
}

/** Brouillon → payload API (champs vides omis, `address` reconstruite). */
export function agencyPayload(draft: AgencyDraft): Record<string, unknown> {
  const payload: Record<string, unknown> = {
    name: draft.name.trim(),
    code: draft.code.trim() || null,
    short_code: draft.short_code.trim().toUpperCase() || null,
    phone: draft.phone.trim() || null,
    email: draft.email.trim() || null,
    is_active: draft.is_active,
    address: { street: draft.street.trim() || undefined, city: draft.city.trim() },
  };
  return payload;
}

/** Ajoute ou retire un identifiant (liste d'affectation). */
export function toggleId(ids: number[], id: number): number[] {
  return ids.includes(id) ? ids.filter((value) => value !== id) : [...ids, id];
}

/** Différence entre deux ensembles d'affectations. */
export function assignmentDiff(
  current: number[],
  next: number[],
): { toAdd: number[]; toRemove: number[] } {
  const currentSet = new Set(current);
  const nextSet = new Set(next);
  return {
    toAdd: [...nextSet].filter((id) => !currentSet.has(id)).sort((a, b) => a - b),
    toRemove: [...currentSet].filter((id) => !nextSet.has(id)).sort((a, b) => a - b),
  };
}
