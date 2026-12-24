import { accountingRubrics } from "./accounting-rubrics";
import { NAV_ITEMS, currentLocation, isNavGroup } from "./nav-config";

const pages = (NAV_ITEMS.find((item) => item.href === "/dashboard/accounting")
  ?.children ?? []).flatMap((child) => (isNavGroup(child) ? child.items : [child]));

describe("accountingRubrics", () => {
  it("range chaque page une seule fois, sans en perdre", () => {
    const shown = accountingRubrics().flatMap((rubric) => rubric.items);
    expect(shown).toHaveLength(pages.length);
    expect(new Set(shown)).toEqual(new Set(pages));
    expect(accountingRubrics().map((rubric) => rubric.label)).not.toContain("Autres");
  });

  it("masque les pages interdites et les rubriques vides", () => {
    const rubrics = accountingRubrics((permission) => permission === "audit_log:view");
    expect(rubrics).toHaveLength(1);
    expect(rubrics[0].items[0].href).toBe("/dashboard/accounting/audit");
  });
});

describe("currentLocation", () => {
  it.each([
    ["/", null, "Applications"],
    ["/dashboard", null, "Tableau de bord"],
    ["/dashboard/invoicing/12", null, "Facturation"],
    ["/dashboard/accounting/ledger", "Comptabilité", "Grand livre"],
    ["/dashboard/sales/orders/", "Ventes", "Commandes"],
  ])("%s", (path, module, page) => {
    expect(currentLocation(path)).toEqual({ module, page });
  });

  it("n'annonce pas le tableau de bord sur une page inconnue", () => {
    expect(currentLocation("/dashboard/inconnu", "Page")).toEqual({
      module: null,
      page: "Page",
    });
  });
});
