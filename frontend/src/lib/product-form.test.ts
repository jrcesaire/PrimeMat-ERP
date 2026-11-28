/** Tests de la logique du formulaire produit par onglets. */
import {
  buildProductPayload,
  EMPTY_PRODUCT_FORM,
  visibleTabs,
} from "./product-form";

const BASE = {
  ...EMPTY_PRODUCT_FORM,
  name: "Produit test",
  categoryId: 3,
  sellingPrice: 1500,
  pricePerMeter: 900,
  saleUnitId: 4,
};

describe("visibleTabs", () => {
  it("affiche ventes/prix et achats quand les deux portées sont cochées", () => {
    expect(visibleTabs(BASE)).toEqual([
      "general",
      "attributes",
      "sales",
      "prices",
      "purchases",
      "inventory",
    ]);
  });

  it("masque achats quand la portée Achats est décochée", () => {
    const tabs = visibleTabs({ ...BASE, enablePurchases: false });
    expect(tabs).not.toContain("purchases");
    expect(tabs).toContain("sales");
    expect(tabs).toContain("inventory");
  });

  it("ne garde que général et attributs sans aucune portée", () => {
    expect(
      visibleTabs({ ...BASE, enableSales: false, enablePurchases: false }),
    ).toEqual(["general", "attributes"]);
  });
});

describe("buildProductPayload", () => {
  it("mappe Biens + suivi de stock vers stockable", () => {
    const payload = buildProductPayload(
      { ...BASE, productType: "goods", trackInventory: true },
      "unit",
    );
    expect(payload.storage_type).toBe("stockable");
    expect(payload.track_inventory).toBe(true);
    expect(payload.product_type).toBe("goods");
  });

  it("mappe Biens sans suivi vers on_demand", () => {
    expect(
      buildProductPayload({ ...BASE, trackInventory: false }, "unit").storage_type,
    ).toBe("on_demand");
  });

  it("force service : pas de suivi d'inventaire", () => {
    const payload = buildProductPayload(
      { ...BASE, productType: "service", trackInventory: true },
      "unit",
    );
    expect(payload.storage_type).toBe("service");
    expect(payload.track_inventory).toBe(false);
  });

  it("n'envoie que le prix pertinent selon le mode de vente", () => {
    expect(buildProductPayload(BASE, "unit").selling_price).toBe(1500);
    expect(buildProductPayload(BASE, "unit").price_per_meter).toBeUndefined();
    expect(buildProductPayload(BASE, "length").selling_price).toBeUndefined();
    expect(buildProductPayload(BASE, "length").price_per_meter).toBe(900);
    expect(buildProductPayload(BASE, "dual").unit_length).toBe(2.5);
  });

  it("sépare les taxes de vente et d'achat", () => {
    const payload = buildProductPayload(
      { ...BASE, taxesSale: [1, 2], taxesPurchase: [2] },
      "unit",
    );
    expect(payload.taxes).toEqual([
      { tax_id: 1, tax_type: "sale" },
      { tax_id: 2, tax_type: "sale" },
      { tax_id: 2, tax_type: "purchase" },
    ]);
  });

  it("convertit les produits liés et filtre les lignes de prix vides", () => {
    const payload = buildProductPayload(
      {
        ...BASE,
        related: [{ id: 9, name: "Accessoire", relationType: "accessory" }],
        priceLines: [
          { label: "Public", price: 1500, minQuantity: 1 },
          { label: "   ", price: 0, minQuantity: 1 },
          { label: "Grossiste", price: 1300, minQuantity: 10 },
        ],
      },
      "unit",
    );
    expect(payload.related).toEqual([
      { related_product_id: 9, relation_type: "accessory" },
    ]);
    expect(payload.price_lines).toEqual([
      { label: "Public", price: 1500, min_quantity: 1 },
      { label: "Grossiste", price: 1300, min_quantity: 10 },
    ]);
  });

  it("transforme les textes vides en null", () => {
    const payload = buildProductPayload(
      { ...BASE, internalNotes: "   ", ribbon: " Nouveau " },
      "unit",
    );
    expect(payload.internal_notes).toBeNull();
    expect(payload.ribbon).toBe("Nouveau");
  });
});
