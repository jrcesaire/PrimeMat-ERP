/**
 * Lignes de facture — lecture des forfaits de pied et charge utile d'édition.
 *
 * Le serveur matérialise la remise globale et l'expédition en lignes
 * forfaitaires (position ≥ 9998) : l'éditeur les extrait pour les présenter
 * comme deux champs, puis les renvoie séparément — le serveur les reconstruit.
 */
import { sectionNames } from "./document-sections";
import type { Product } from "./types";
import type { PricedLine } from "./sales-lines";

/** Seuil des positions de pied de facture (remise 9998, expédition 9999). */
export const FOOTER_POSITION = 9998;

interface PositionedLine {
  position?: number | null;
  subtotal?: number | null;
}

/** Vrai pour une ligne forfaitaire de pied de facture. */
export function isFooterLine(line: PositionedLine): boolean {
  return (line.position ?? 0) >= FOOTER_POSITION;
}

export interface InvoiceFooterSplit<T extends PositionedLine> {
  /** Lignes de marchandises (produits). */
  goods: T[];
  /** Montant de l'expédition (0 si absente). */
  shipping: number;
  /** Montant positif de la remise globale (0 si absente). */
  discount: number;
}

/**
 * Sépare marchandises et forfaits de pied.
 *
 * Le signe fait foi : une ligne de pied positive est une expédition, une
 * ligne négative est la remise globale (plafonnée au HT par le serveur).
 */
export function splitInvoiceLines<T extends PositionedLine>(
  lines: T[],
): InvoiceFooterSplit<T> {
  const goods: T[] = [];
  let shipping = 0;
  let discount = 0;
  for (const line of lines) {
    const subtotal = Number(line.subtotal ?? 0);
    if (!isFooterLine(line)) {
      goods.push(line);
      continue;
    }
    if (subtotal >= 0) shipping += subtotal;
    else discount += -subtotal;
  }
  return {
    goods,
    shipping: Math.round(shipping * 100) / 100,
    discount: Math.round(discount * 100) / 100,
  };
}

/** Ligne éditable (compatible `LineState` de l'éditeur de lignes). */
export interface EditableInvoiceLine extends PricedLine {
  key: number;
  section?: string;
  variant_id: number | null;
  variant_value_ids?: number[];
  description: string;
}

/** Ligne envoyée à `PUT /invoicing/invoices/{id}`. */
export interface InvoiceLinePayload {
  product_id: number;
  variant_id: number | null;
  variant_value_ids: number[];
  section_name: string | null;
  description: string | null;
  quantity: number;
  unit: string | null;
  sell_by_length: boolean;
  unit_price: number;
  discount_percent: number;
  cuts?: { quantity: number; length: number }[];
}

/**
 * Construit les lignes de la facture à partir de l'état de l'écran.
 *
 * Mêmes règles que le devis : une ligne sans produit n'est pas facturable ;
 * un produit vendu au mètre (ou une ligne BAC) part en sous-lignes
 * « quantité × longueur » ; la pièce standard reste une quantité.
 */
export function buildInvoiceLinesPayload<T extends EditableInvoiceLine>(
  lines: T[],
  productOf: (line: T) => Product | null,
): InvoiceLinePayload[] {
  const sections = sectionNames(lines);
  return lines
    .filter((line): line is T & { product_id: number } =>
      line.product_id != null,
    )
    .map((line) => {
      const product = productOf(line);
      const isBac =
        !!product &&
        (product.sale_mode === "length" ||
          (line.sell_by_length && !line.standard_piece));
      const base = {
        product_id: line.product_id,
        variant_id: line.variant_id,
        variant_value_ids: line.variant_value_ids ?? [],
        section_name: sections.get(line.key) ?? null,
        description: line.description?.trim() || null,
        unit_price: line.unit_price,
        discount_percent: line.discount_percent,
      };
      if (isBac) {
        return {
          ...base,
          quantity: 1,
          unit: "ml",
          sell_by_length: true,
          cuts: line.cuts
            .filter((cut) => Number(cut.length) > 0 && Number(cut.quantity) > 0)
            .map((cut) => ({
              quantity: cut.quantity,
              length: cut.length,
            })),
        };
      }
      return {
        ...base,
        quantity: line.quantity,
        unit: line.standard_piece
          ? "pièce"
          : ((product as unknown as { unit?: string } | null)?.unit ?? "u"),
        sell_by_length: false,
      };
    });
}
