/**
 * Tests des feature flags (lot L0).
 *
 * Les valeurs lues au build sont figées dans le module : les assertions
 * passent donc par le paramètre `overrides`, qui reproduit exactement la même
 * logique de lecture.
 */
import { enabledFlags, isFeatureEnabled, parseFlag } from "./flags";

describe("parseFlag", () => {
  it("reconnaît les valeurs activées", () => {
    for (const value of ["1", "true", "TRUE", "yes", "on", " on "]) {
      expect(parseFlag(value)).toBe(true);
    }
  });

  it("refuse tout le reste", () => {
    for (const value of ["0", "false", "no", "off", "", "  ", "oui"]) {
      expect(parseFlag(value)).toBe(false);
    }
  });

  it("traite l'absence de valeur comme désactivé", () => {
    expect(parseFlag(undefined)).toBe(false);
    expect(parseFlag(null)).toBe(false);
  });
});

describe("isFeatureEnabled", () => {
  it("utilise la valeur fournie en override", () => {
    expect(isFeatureEnabled("documentSend", { documentSend: "1" })).toBe(true);
    expect(isFeatureEnabled("documentSend", { documentSend: "0" })).toBe(false);
  });

  it("vaut false par défaut quand la variable est absente", () => {
    expect(isFeatureEnabled("entityTable", { entityTable: undefined })).toBe(false);
  });
});

describe("enabledFlags", () => {
  it("ne renvoie que les flags actifs", () => {
    // Aucune variable n'est définie pendant les tests : la liste est vide.
    expect(Array.isArray(enabledFlags())).toBe(true);
    expect(enabledFlags().every((flag) => isFeatureEnabled(flag))).toBe(true);
  });
});
