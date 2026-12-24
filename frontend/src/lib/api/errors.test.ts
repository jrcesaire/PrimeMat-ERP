import { readableDetail } from "./errors";

describe("readableDetail", () => {
  it("conserve un message texte", () => {
    expect(readableDetail("Stock insuffisant")).toEqual({
      message: "Stock insuffisant",
    });
  });

  it("extrait le message et le code d'un refus codé", () => {
    expect(
      readableDetail({ code: "credit_limit", message: "Plafond dépassé" }),
    ).toEqual({ code: "credit_limit", message: "Plafond dépassé" });
  });

  it("traduit une saisie invalide en désignant la ligne", () => {
    expect(
      readableDetail([
        { type: "greater_than", loc: ["body", "lines", 1, "quantity"], ctx: { gt: 0 } },
        { type: "less_than_equal", loc: ["body", "discount_percent"], ctx: { le: 100 } },
      ]).message,
    ).toBe(
      "Ligne 2 — Quantité : doit être supérieur à 0 ; Remise (%) : ne peut pas dépasser 100",
    );
  });

  it("ne produit rien sans détail", () => {
    expect(readableDetail(undefined)).toEqual({});
  });
});
