import { readFileSync } from "node:fs";
import { join } from "node:path";

import { daySummary, monthDelta, monthName, navCapacity, sparkPath } from "./atelier";
import { DISPLAY_OPTIONS, parseDisplay } from "./display";

describe("affichage Atelier", () => {
  it("est proposé et reconnu, y compris par le script d'amorçage", () => {
    expect(DISPLAY_OPTIONS.map((option) => option.key)).toContain("atelier");
    expect(parseDisplay("atelier")).toBe("atelier");
    const layout = readFileSync(join(__dirname, "../app/layout.tsx"), "utf8");
    for (const { key } of DISPLAY_OPTIONS) {
      if (key !== "classic") expect(layout).toContain(`v==="${key}"`);
    }
  });
});

describe("navCapacity", () => {
  it("garde toujours « Plus », et n'ajoute que ce qui tient", () => {
    expect(navCapacity(["Ventes", "Stock"], 0)).toBe(1);
    expect(navCapacity(["Ventes", "Stock"], 240)).toBe(2);
    expect(navCapacity(["Ventes", "Stock"], 2000)).toBe(3);
  });
});

describe("daySummary", () => {
  it("accorde et enchaîne les points en attente", () => {
    expect(daySummary({ requests: 0, openInvoices: 0, draftOrders: 0 })).toBe(
      "Rien en attente : tout est à jour.",
    );
    expect(daySummary({ requests: 1, openInvoices: 0, draftOrders: 0 })).toBe(
      "1 demande de devis à traiter.",
    );
    expect(daySummary({ requests: 2, openInvoices: 1, draftOrders: 3 })).toBe(
      "2 demandes de devis à traiter, 1 facture à encaisser et 3 commandes en brouillon.",
    );
  });
});

describe("monthDelta", () => {
  it("compare les deux derniers mois terminés, sans rien inventer", () => {
    expect(monthDelta([100, 125, 3])).toBe(25);
    expect(monthDelta([100, 50, 0])).toBe(-50);
    expect(monthDelta([0, 80, 10])).toBeNull();
    expect(monthDelta([])).toBeNull();
  });
});

describe("monthName", () => {
  it("écrit le mois en toutes lettres", () => {
    expect(monthName("2026-09")).toBe("sept.");
    expect(monthName("2026-12", "long")).toBe("décembre");
    expect(monthName("total")).toBe("total");
  });
});

describe("sparkPath", () => {
  it("occupe toute la surface et ne trace rien sans variation", () => {
    expect(sparkPath([0, 10], 80, 24)).toBe("M0 24 L80 0");
    expect(sparkPath([5, 5], 80, 24)).toBe("");
    expect(sparkPath([], 80, 24)).toBe("");
    expect(sparkPath([5], 80, 24)).toBe("");
  });
});
