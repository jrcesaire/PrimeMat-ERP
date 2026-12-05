/** Tests des règles d'affichage de la disponibilité produit × établissement. */
import {
  SELLABILITY_HINTS,
  SELLABILITY_LABELS,
  bulkMessage,
  bulkReport,
  nextToggle,
  sellability,
} from "./availability";
import type { AvailabilityItem } from "./types";

const item = (over: Partial<AvailabilityItem> = {}): AvailabilityItem => ({
  product_id: 1,
  reference: "TST-001",
  name: "Ciment 50 kg",
  category_id: 1,
  category_name: "Ciment",
  status: "draft",
  is_active_for_agency: true,
  enable_sales: true,
  ...over,
});

describe("sellability", () => {
  it("un brouillon n'est jamais vendable, même activé", () => {
    expect(sellability(item({ status: "draft" }))).toBe("draft");
  });

  it("un produit retiré du site l'est meme si le socle l'autorise", () => {
    expect(
      sellability(item({ status: "sent", is_active_for_agency: false })),
    ).toBe("removed_here");
  });

  it("la vente désactivée au socle prime sur la bascule", () => {
    expect(sellability(item({ status: "sent", enable_sales: false }))).toBe(
      "sales_disabled",
    );
  });

  it("un produit publié, vendable et actif ici est vendable", () => {
    expect(
      sellability(item({ status: "sent", enable_sales: true })),
    ).toBe("sellable");
  });

  it("nomme chaque cas et explique pourquoi", () => {
    for (const key of [
      "sellable",
      "removed_here",
      "sales_disabled",
      "draft",
    ] as const) {
      expect(SELLABILITY_LABELS[key]).toBeTruthy();
      expect(SELLABILITY_HINTS[key]).toBeTruthy();
    }
  });
});

describe("nextToggle", () => {
  it("inverse l'état courant", () => {
    expect(nextToggle(item({ is_active_for_agency: true }))).toBe(false);
    expect(nextToggle(item({ is_active_for_agency: false }))).toBe(true);
  });
});

describe("bulkMessage", () => {
  it("annonce le retrait et le périmètre local", () => {
    const message = bulkMessage("la catégorie Ciment", false, 12);
    expect(message).toMatch(/^Retirer 12 produit\(s\) de la catégorie Ciment/);
    expect(message).toMatch(/Les autres sites ne changent pas/);
  });

  it("annonce la réactivation", () => {
    const message = bulkMessage("la sélection", true, 3);
    expect(message).toMatch(/^Réactiver 3 produit\(s\)/);
    expect(message).toMatch(/redeviendront proposés/);
  });

  it("accepte une cible dont le nombre est inconnu", () => {
    expect(bulkMessage("la catégorie Ciment", false, null)).toMatch(
      /^Retirer la catégorie Ciment/,
    );
  });
});

describe("bulkReport", () => {
  it("compte le bon côté selon l'action", () => {
    expect(bulkReport({ products: 3, disabled: 3, enabled: 0 }, false)).toBe(
      "3 produit(s) retiré(s).",
    );
    expect(bulkReport({ products: 3, disabled: 0, enabled: 3 }, true)).toBe(
      "3 produit(s) réactivé(s).",
    );
  });

  it("ne prétend rien quand la cible est vide", () => {
    expect(bulkReport({ products: 0, disabled: 0, enabled: 0 }, false)).toBe(
      "Aucun produit concerné.",
    );
  });
});
