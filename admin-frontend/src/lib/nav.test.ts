/**
 * Tests de la navigation de la console.
 *
 * Deux propriétés comptent : l'entrée active suit l'URL (y compris les fiches
 * `/…/12`), et une entrée sans permission n'apparaît jamais.
 */
import { CONSOLE_NAV, activeNavKey, visibleNav } from "./nav";

describe("activeNavKey", () => {
  it("allume l'accueil sur la racine", () => {
    expect(activeNavKey("/console")).toBe("accueil");
    expect(activeNavKey("/console/")).toBe("accueil");
  });

  it("suit la section", () => {
    expect(activeNavKey("/console/utilisateurs")).toBe("utilisateurs");
    expect(activeNavKey("/console/roles")).toBe("roles");
    expect(activeNavKey("/console/etablissements")).toBe("etablissements");
    expect(activeNavKey("/console/catalogue")).toBe("catalogue");
    expect(activeNavKey("/console/audit")).toBe("audit");
  });

  it("garde l'entrée allumée sur une fiche détaillée", () => {
    expect(activeNavKey("/console/utilisateurs/12")).toBe("utilisateurs");
    expect(activeNavKey("/console/roles/new")).toBe("roles");
  });

  it("retombe sur l'accueil pour une section inconnue", () => {
    expect(activeNavKey("/console/inconnu")).toBe("accueil");
    expect(activeNavKey(null)).toBe("accueil");
    expect(activeNavKey("")).toBe("accueil");
  });
});

describe("visibleNav", () => {
  it("montre tout à un superutilisateur", () => {
    expect(visibleNav(() => true)).toHaveLength(CONSOLE_NAV.length);
  });

  it("filtre sur la permission exacte", () => {
    const keys = visibleNav((permission) => permission === "user:view").map(
      (item) => item.key,
    );
    expect(keys).toEqual(["utilisateurs"]);
  });

  it("ne montre rien sans aucune permission", () => {
    expect(visibleNav(() => false)).toHaveLength(0);
  });

  it("déclare une permission pour toutes les sections sauf l'accueil", () => {
    for (const item of CONSOLE_NAV) {
      if (item.key === "accueil") {
        expect(item.permission).toBeUndefined();
      } else {
        expect(item.permission).toBeTruthy();
      }
    }
  });

  it("n'a ni doublon de clé ni doublon d'URL", () => {
    const keys = CONSOLE_NAV.map((item) => item.key);
    const hrefs = CONSOLE_NAV.map((item) => item.href);
    expect(new Set(keys).size).toBe(keys.length);
    expect(new Set(hrefs).size).toBe(hrefs.length);
  });
});
