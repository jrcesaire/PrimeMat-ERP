/**
 * Tests des lignes de facture : forfaits de pied + charge utile d'édition.
 */
import {
  buildInvoiceLinesPayload,
  isFooterLine,
  splitInvoiceLines,
  type EditableInvoiceLine,
} from "./invoice-lines";
import type { Product } from "./types";

interface TestLine {
  id: number;
  position: number;
  subtotal: number;
}

const lines: TestLine[] = [
  { id: 1, position: 0, subtotal: 100_000 },
  { id: 2, position: 0, subtotal: 20_000 },
  { id: 3, position: 9999, subtotal: 5_000 },
  { id: 4, position: 9998, subtotal: -10_000 },
];

describe("isFooterLine", () => {
  it("détecte les forfaits de pied", () => {
    expect(isFooterLine({ position: 0, subtotal: 1 })).toBe(false);
    expect(isFooterLine({ position: 9998, subtotal: -1 })).toBe(true);
    expect(isFooterLine({ position: 9999, subtotal: 1 })).toBe(true);
  });

  it("traite une position absente comme une marchandise", () => {
    expect(isFooterLine({ subtotal: 10 })).toBe(false);
  });
});

describe("splitInvoiceLines", () => {
  it("sépare marchandises, expédition et remise", () => {
    const result = splitInvoiceLines(lines);
    expect(result.goods.map((line) => line.id)).toEqual([1, 2]);
    expect(result.shipping).toBe(5_000);
    expect(result.discount).toBe(10_000);
  });

  it("renvoie zéro quand aucun forfait n'existe", () => {
    expect(splitInvoiceLines([lines[0]])).toMatchObject({
      shipping: 0,
      discount: 0,
    });
  });
});

const produitSimple = {
  id: 1,
  sale_mode: "unit",
  unit: "sac",
  unit_length: null,
} as unknown as Product;

const produitBac = {
  id: 2,
  sale_mode: "length",
  unit: "ml",
  unit_length: null,
} as unknown as Product;

function ligne(patch: Partial<EditableInvoiceLine>): EditableInvoiceLine {
  return {
    key: 1,
    product_id: 1,
    variant_id: null,
    variant_value_ids: [],
    description: "Ciment",
    unit_price: 1_000,
    discount_percent: 0,
    sell_by_length: false,
    quantity: 2,
    cuts: [],
    ...patch,
  };
}

describe("buildInvoiceLinesPayload", () => {
  it("ignore les lignes sans produit", () => {
    expect(buildInvoiceLinesPayload([ligne({ product_id: null })], () => null)).toEqual(
      [],
    );
  });

  it("conserve la quantité d'une ligne standard", () => {
    const payload = buildInvoiceLinesPayload([ligne({})], () => produitSimple);
    expect(payload).toHaveLength(1);
    expect(payload[0]).toMatchObject({
      product_id: 1,
      quantity: 2,
      unit: "sac",
      sell_by_length: false,
      description: "Ciment",
    });
    expect(payload[0].cuts).toBeUndefined();
  });

  it("transmet les sous-lignes d'une vente au mètre", () => {
    const payload = buildInvoiceLinesPayload(
      [
        ligne({
          product_id: 2,
          sell_by_length: true,
          unit_price: 1_800,
          cuts: [
            { quantity: 2, length: 3.5 },
            { quantity: 1, length: 0 },
          ],
        }),
      ],
      () => produitBac,
    );
    expect(payload[0]).toMatchObject({
      product_id: 2,
      quantity: 1,
      unit: "ml",
      sell_by_length: true,
    });
    // La coupe de longueur nulle est écartée.
    expect(payload[0].cuts).toEqual([{ quantity: 2, length: 3.5 }]);
  });
});
