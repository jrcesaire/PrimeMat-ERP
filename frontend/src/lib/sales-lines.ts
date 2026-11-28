/**
 * Lignes de document de vente — totaux partagés devis / facture.
 *
 * Le calcul est le même d'un bout à l'autre du parcours (devis → commande →
 * facture) : quantité × prix (ou Σ quantité × longueur pour le BAC), puis
 * remise de ligne. Le serveur refait le calcul à l'enregistrement ; cette
 * fonction ne sert qu'à l'affichage et à l'empreinte du formulaire.
 */
import type { Product } from "./types";

/** Champs d'une ligne nécessaires au calcul (compatible `LineState`). */
export interface PricedLine {
  product_id: number | null;
  unit_price: number;
  discount_percent: number;
  sell_by_length: boolean;
  /** Produit « dual » vendu à la pièce standard (longueur = unit_length). */
  standard_piece?: boolean;
  quantity: number;
  cuts: { quantity: number; length: number }[];
}

export interface LineTotals {
  /** Quantité « métier » : mètres linéaires pour le BAC, sinon la quantité. */
  totalLength: number;
  /** Montant de la ligne, remise de ligne déduite. */
  subtotal: number;
}

/** Totaux d'une ligne selon son mode de vente. */
export function lineTotals(
  line: PricedLine,
  product: Pick<Product, "unit_length"> | null,
): LineTotals {
  // Une ligne sans produit n'est pas facturable : ni quantité, ni montant.
  if (line.product_id == null) return { totalLength: 0, subtotal: 0 };
  const price = Number(line.unit_price) || 0;
  const disc = (Number(line.discount_percent) || 0) / 100;
  if (line.sell_by_length) {
    const totalLength = line.cuts.reduce(
      (sum, cut) =>
        sum + (Number(cut.quantity) || 0) * (Number(cut.length) || 0),
      0,
    );
    const raw = line.cuts.reduce(
      (sum, cut) =>
        sum +
        (Number(cut.quantity) || 0) * (Number(cut.length) || 0) * price,
      0,
    );
    return { totalLength, subtotal: raw * (1 - disc) };
  }
  if (line.standard_piece) {
    const unitLength = Number(product?.unit_length) || 0;
    const totalLength = (Number(line.quantity) || 0) * unitLength;
    return { totalLength, subtotal: totalLength * price * (1 - disc) };
  }
  const totalLength = Number(line.quantity) || 0;
  return { totalLength, subtotal: totalLength * price * (1 - disc) };
}
