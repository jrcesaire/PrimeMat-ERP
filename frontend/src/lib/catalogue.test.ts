/** Tests de la logique catalogue (normalisation, suggestions, payload). */
import {
  buildAttributesPayload,
  draftFromAttribute,
  hasExactProperty,
  matchProperties,
  normalizeLabel,
} from "./catalogue";
import type { ProductAttribute } from "./types";

const PROPERTIES = [
  { id: 1, name: "Couleur" },
  { id: 2, name: "Épaisseur" },
  { id: 3, name: "Finition" },
  { id: 4, name: "Couleur de finition" },
];

describe("normalizeLabel", () => {
  it("ignore accents, casse et espaces superflus", () => {
    expect(normalizeLabel("  ÉPAISSEUR ")).toBe("epaisseur");
    expect(normalizeLabel("Epaisseur")).toBe("epaisseur");
  });

  it("tolère null et vide", () => {
    expect(normalizeLabel(null)).toBe("");
    expect(normalizeLabel("   ")).toBe("");
  });
});

describe("matchProperties", () => {
  it("cherche au milieu du libellé (exigence « contient »)", () => {
    const matches = matchProperties(PROPERTIES, "coul");
    expect(matches.map((p) => p.name)).toEqual([
      "Couleur",
      "Couleur de finition",
    ]);
  });

  it("ignore les accents de la saisie", () => {
    expect(matchProperties(PROPERTIES, "epaisseur")[0].name).toBe("Épaisseur");
  });

  it("classe les préfixes avant les correspondances internes", () => {
    const matches = matchProperties(PROPERTIES, "finition");
    expect(matches[0].name).toBe("Finition");
    expect(matches[1].name).toBe("Couleur de finition");
  });

  it("renvoie tout pour une saisie vide et respecte la limite", () => {
    expect(matchProperties(PROPERTIES, "", 2)).toHaveLength(2);
  });

  it("renvoie une liste vide si rien ne correspond", () => {
    expect(matchProperties(PROPERTIES, "zzz")).toEqual([]);
  });
});

describe("hasExactProperty", () => {
  it("reconnaît un libellé existant sans accents", () => {
    expect(hasExactProperty(PROPERTIES, "epaisseur")).toBe(true);
    expect(hasExactProperty(PROPERTIES, "Epaisseurs")).toBe(false);
  });
});

describe("draftFromAttribute", () => {
  it("reprend identifiant, nom et valeurs", () => {
    const attribute: ProductAttribute = {
      property_id: 2,
      name: "Épaisseur",
      position: 0,
      values: [
        { id: 10, value: "30/100", price_delta: 0, price_per_meter_delta: 0, purchase_price_delta: 0 },
      ],
    };
    expect(draftFromAttribute(attribute)).toEqual({
      propertyId: 2,
      name: "Épaisseur",
      values: ["30/100"],
    });
  });
});

describe("buildAttributesPayload", () => {
  it("envoie un identifiant pour une propriété existante", () => {
    expect(
      buildAttributesPayload([{ propertyId: 2, name: "Épaisseur", values: [] }]),
    ).toEqual([{ property_id: 2 }]);
  });

  it("envoie un nom pour une propriété à créer, avec ses valeurs", () => {
    expect(
      buildAttributesPayload([
        { propertyId: null, name: " Finition ", values: ["Mate"] },
      ]),
    ).toEqual([{ name: "Finition", values: ["Mate"] }]);
  });

  it("ignore une ligne vide", () => {
    expect(
      buildAttributesPayload([{ propertyId: null, name: "   ", values: [] }]),
    ).toEqual([]);
  });
});
