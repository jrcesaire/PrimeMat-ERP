/**
 * Tests des totaux de ligne partagés devis / facture.
 */
import { lineTotals, type PricedLine } from "./sales-lines";

const produit = { unit_length: 6 };

function ligne(patch: Partial<PricedLine> = {}): PricedLine {
  return {
    product_id: 1,
    unit_price: 1_000,
    discount_percent: 0,
    sell_by_length: false,
    quantity: 2,
    cuts: [],
    ...patch,
  };
}

describe("lineTotals", () => {
  it("ignore une ligne sans produit", () => {
    expect(lineTotals(ligne({ product_id: null }), produit)).toEqual({
      totalLength: 0,
      subtotal: 0,
    });
  });

  it("calcule une ligne à la pièce", () => {
    expect(lineTotals(ligne(), produit)).toEqual({
      totalLength: 2,
      subtotal: 2_000,
    });
  });

  it("applique la remise de ligne", () => {
    expect(lineTotals(ligne({ discount_percent: 10 }), produit).subtotal).toBe(
      1_800,
    );
  });

  it("additionne les coupes (vente au mètre)", () => {
    const result = lineTotals(
      ligne({
        sell_by_length: true,
        unit_price: 1_800,
        cuts: [
          { quantity: 2, length: 3.5 },
          { quantity: 1, length: 2 },
        ],
      }),
      produit,
    );
    expect(result.totalLength).toBe(9);
    expect(result.subtotal).toBe(16_200);
  });

  it("convertit une pièce standard en mètres (produit dual)", () => {
    const result = lineTotals(
      ligne({ standard_piece: true, quantity: 3, unit_price: 1_800 }),
      produit,
    );
    expect(result.totalLength).toBe(18);
    expect(result.subtotal).toBe(32_400);
  });
});
