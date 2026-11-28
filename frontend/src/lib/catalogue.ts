/**
 * Logique pure du catalogue côté client.
 *
 * Elle reproduit la normalisation du serveur (« Épaisseur » = « epaisseur »)
 * pour que la suggestion de propriétés du formulaire produit ne propose jamais
 * deux fois le même libellé.
 */
import type {
  ProductAttribute,
  ProductAttributeDraft,
  ProductAttributePayload,
} from "./types";

/** Minuscules, sans accents, espaces normalisés. */
export function normalizeLabel(raw: string | null | undefined): string {
  return (raw ?? "")
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .trim()
    .replace(/\s+/g, " ");
}

export interface PropertyLike {
  id: number;
  name: string;
}

/**
 * Propriétés dont le libellé **contient** la saisie, préfixe d'abord.
 * Une requête vide renvoie la bibliothèque dans son ordre d'origine.
 */
export function matchProperties<T extends PropertyLike>(
  properties: T[],
  query: string,
  limit = 8,
): T[] {
  const needle = normalizeLabel(query);
  return properties
    .map((property) => ({ property, name: normalizeLabel(property.name) }))
    .filter((entry) => (needle ? entry.name.includes(needle) : true))
    .sort((a, b) => {
      const aPrefix = needle && a.name.startsWith(needle) ? 0 : 1;
      const bPrefix = needle && b.name.startsWith(needle) ? 0 : 1;
      return aPrefix - bPrefix || a.name.localeCompare(b.name, "fr");
    })
    .slice(0, limit)
    .map((entry) => entry.property);
}

/** Vrai si une propriété porte déjà ce libellé (comparaison normalisée). */
export function hasExactProperty(
  properties: PropertyLike[],
  name: string,
): boolean {
  const needle = normalizeLabel(name);
  return properties.some((property) => normalizeLabel(property.name) === needle);
}

/** Convertit un attribut renvoyé par l'API en brouillon d'édition. */
export function draftFromAttribute(
  attribute: ProductAttribute,
): ProductAttributeDraft {
  return {
    propertyId: attribute.property_id,
    name: attribute.name,
    values: attribute.values.map((value) => value.value),
  };
}

/** Charge utile serveur : seules les lignes renseignées sont envoyées. */
export function buildAttributesPayload(
  drafts: ProductAttributeDraft[],
): ProductAttributePayload[] {
  return drafts
    .filter((draft) => draft.propertyId !== null || draft.name.trim().length > 0)
    .map((draft) => ({
      ...(draft.propertyId !== null
        ? { property_id: draft.propertyId }
        : { name: draft.name.trim() }),
      ...(draft.values.length > 0 ? { values: draft.values } : {}),
    }));
}
