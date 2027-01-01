/**
 * Affichages « Classique » et « Brume ».
 *
 * Verrouille la promesse faite à l'utilisateur : l'affichage classique reste
 * celui par défaut, et Brume ne le modifie pas.
 */
import { readFileSync } from "node:fs";
import { join } from "node:path";

import { railCapacity, splitModules } from "./brume-rail";
import { DEFAULT_DISPLAY, DISPLAY_KEY, parseDisplay } from "./display";
import { moduleOfRoute } from "./nav-config";

const read = (relative: string) =>
  readFileSync(join(__dirname, "..", "..", relative), "utf8");

describe("choix de l'affichage", () => {
  it("reste classique sans choix explicite ou avec une valeur inconnue", () => {
    expect(DEFAULT_DISPLAY).toBe("classic");
    for (const value of [undefined, null, "", "autre"]) {
      expect(parseDisplay(value)).toBe("classic");
    }
    expect(parseDisplay("brume")).toBe("brume");
  });

  it("lit la même clé dans le script d'amorçage", () => {
    expect(read("src/app/layout.tsx")).toContain(`getItem("${DISPLAY_KEY}")`);
  });

  it("garde une valeur de repli à chaque variable de `tailwind.config.js`", () => {
    const config = read("tailwind.config.js");
    const jetons = config.match(/var\(--(?:fs|lh|sp)-[^)]*\)/g) ?? [];
    expect(jetons.length).toBeGreaterThan(15);
    for (const jeton of jetons) expect(jeton).toMatch(/, [\d.]+(px|rem)\)$/);
  });

  it("ne définit ces variables que sous l'affichage Brume", () => {
    const [classique] = read("src/app/globals.css").split("AFFICHAGE « BRUME »");
    expect(classique).not.toMatch(/--(?:fs|lh|sp)-/);
  });
});

describe("cadre du tableau de bord", () => {
  it("rend la page à un seul endroit (sinon la caisse perd la vente en cours)", () => {
    // Deux emplacements = page recréée au passage en plein écran.
    const layout = read("src/app/dashboard/layout.tsx");
    expect(layout.match(/\{children\}/g)).toHaveLength(1);
    // En plein écran, seul le réglage change : l'enveloppe reste en place.
    expect(layout).toContain("<FormScreenProvider enabled={!posFocus}>");
  });
});

describe("menu Brume", () => {
  it("compte les entrées qui tiennent dans la hauteur", () => {
    expect(railCapacity(136)).toBe(2);
    expect(railCapacity(840)).toBe(13);
    expect(railCapacity(0)).toBe(2);
  });

  it("ne perd aucun module : le surplus passe dans « Plus »", () => {
    const modules = ["a", "b", "c", "d"];
    const { shown, hidden } = splitModules(modules, 3);
    expect(shown).toEqual(["a", "b"]);
    expect([...shown, ...hidden]).toEqual(modules);
  });
});

describe("moduleOfRoute", () => {
  it("retient le module le plus précis", () => {
    expect(moduleOfRoute("/dashboard")?.label).toBe("Tableau de bord");
    expect(moduleOfRoute("/dashboard/invoicing/12")?.label).toBe("Facturation");
    expect(moduleOfRoute("/dashboard/sales/pos/vente")?.label).toBe("Point de vente");
    expect(moduleOfRoute("/inconnu")).toBeUndefined();
  });
});
