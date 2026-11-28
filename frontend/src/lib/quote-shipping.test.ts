/**
 * Tests de l'expédition du devis (choix binaire + montant).
 */
import { resolveShipping, shippingSummary } from "./quote-shipping";

const euros = (value: number) => `${value} FCFA`;

describe("resolveShipping", () => {
  it("force le montant à zéro quand l'expédition est incluse", () => {
    expect(resolveShipping(true, 15000)).toEqual({ included: true, amount: 0 });
  });

  it("conserve le montant saisi quand l'expédition n'est pas incluse", () => {
    expect(resolveShipping(false, 15000)).toEqual({
      included: false,
      amount: 15000,
    });
  });

  it("neutralise une saisie vide, négative ou non numérique", () => {
    expect(resolveShipping(false, "").amount).toBe(0);
    expect(resolveShipping(false, null).amount).toBe(0);
    expect(resolveShipping(false, undefined).amount).toBe(0);
    expect(resolveShipping(false, -500).amount).toBe(0);
    expect(resolveShipping(false, "abc").amount).toBe(0);
  });

  it("accepte une saisie sous forme de chaîne (virgule convertie en amont)", () => {
    expect(resolveShipping(false, "2500.5").amount).toBe(2500.5);
  });
});

describe("shippingSummary", () => {
  it("affiche « Incluse » quand le port est offert", () => {
    expect(shippingSummary(true, 15000, euros)).toBe("Incluse");
  });

  it("affiche le montant formaté quand il est renseigné", () => {
    expect(shippingSummary(false, 15000, euros)).toBe("15000 FCFA");
  });

  it("affiche un tiret tant qu'aucun montant n'est saisi", () => {
    expect(shippingSummary(false, 0, euros)).toBe("—");
    expect(shippingSummary(false, null, euros)).toBe("—");
  });
});
