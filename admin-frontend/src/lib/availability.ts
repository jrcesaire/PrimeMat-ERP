/**
 * Règles d'affichage de la disponibilité produit × établissement.
 *
 * Point clé : **une bascule ne suffit pas**. Un produit peut être « actif pour
 * ce site » et rester invendable parce que le socle le dit (brouillon, vente
 * désactivée). L'écran ne doit pas laisser croire le contraire (R-43) — d'où
 * `sellability()`, qui distingue les quatre cas et les nomme.
 */
import type { AvailabilityItem } from "@/lib/types";

export type Sellability = "sellable" | "removed_here" | "sales_disabled" | "draft";

/** État réellement affiché pour un produit, du plus bloquant au plus permissif. */
export function sellability(item: AvailabilityItem): Sellability {
  if ((item.status ?? "").toLowerCase() === "draft") return "draft";
  if (!item.enable_sales) return "sales_disabled";
  if (!item.is_active_for_agency) return "removed_here";
  return "sellable";
}

export const SELLABILITY_LABELS: Record<Sellability, string> = {
  sellable: "Vendable",
  removed_here: "Retiré de ce site",
  sales_disabled: "Vente désactivée au socle",
  draft: "Brouillon",
};

export const SELLABILITY_HINTS: Record<Sellability, string> = {
  sellable: "Proposé à la vente dans cet établissement.",
  removed_here:
    "Absent du catalogue, de la grille du PoS et des devis de cet établissement.",
  sales_disabled:
    "Le produit n'est pas activé à la vente au niveau du socle : la bascule ne change rien.",
  draft: "Un brouillon n'est jamais vendable, même activé (R-43).",
};

/** Valeur à envoyer pour inverser l'état courant du produit. */
export function nextToggle(item: AvailabilityItem): boolean {
  return !item.is_active_for_agency;
}

/**
 * Phrase de confirmation d'une action de masse.
 *
 * `target` décrit la cible en clair (« la catégorie Ciment », « 4 produits
 * sélectionnés ») : une confirmation qui ne dit pas ce qu'elle va toucher
 * n'apprend rien.
 */
export function bulkMessage(
  target: string,
  isActive: boolean,
  knownCount: number | null,
): string {
  const verb = isActive ? "Réactiver" : "Retirer";
  const effect = isActive
    ? "Ces produits redeviendront proposés à la vente dans cet établissement."
    : "Ces produits disparaîtront du catalogue, du PoS et des sélecteurs de vente de cet établissement. Les autres sites ne changent pas.";
  const scope =
    knownCount === null
      ? target
      : `${knownCount} produit(s) de ${target}`;
  return `${verb} ${scope} ? ${effect}`;
}

/** Compte-rendu affiché après une écriture. */
export function bulkReport(
  result: { products: number; disabled: number; enabled: number },
  isActive: boolean,
): string {
  if (result.products === 0) return "Aucun produit concerné.";
  const verb = isActive ? "réactivé(s)" : "retiré(s)";
  const count = isActive ? result.enabled : result.disabled;
  return `${count} produit(s) ${verb}.`;
}
