/**
 * Tests de l'état d'une fiche vis-à-vis du socle partagé (D-06).
 */
import {
  canRestoreGroupVersion,
  findSocleRow,
  socleBadge,
  socleState,
} from "./socle";

describe("socleState", () => {
  it("reconnaît une ligne du socle (agency_id nul)", () => {
    expect(socleState({ agency_id: null, override_of_id: null })).toBe("group");
  });

  it("reconnaît une surcharge locale", () => {
    expect(socleState({ agency_id: 2, override_of_id: 17 })).toBe(
      "personalized",
    );
  });

  it("reconnaît une ligne créée sur le site", () => {
    expect(socleState({ agency_id: 2, override_of_id: null })).toBe("local");
  });

  it("ne conclut rien tant que la fiche n'est pas chargée", () => {
    expect(socleState(null)).toBeNull();
    expect(socleState(undefined)).toBeNull();
  });

  it("ignore les champs absents (réponse partielle)", () => {
    expect(socleState({})).toBe("group");
    expect(socleState({ agency_id: 3 })).toBe("local");
  });
});

describe("socleBadge", () => {
  it("étiquette le socle et les surcharges", () => {
    expect(socleBadge({ agency_id: null })?.label).toBe("Groupe");
    expect(socleBadge({ agency_id: 1, override_of_id: 4 })?.label).toBe(
      "Personnalisé",
    );
  });

  it("n'étiquette pas une ligne locale", () => {
    expect(socleBadge({ agency_id: 1, override_of_id: null })).toBeNull();
    expect(socleBadge(null)).toBeNull();
  });

  it("fournit une explication pour chaque pastille", () => {
    expect(socleBadge({ agency_id: null })?.hint.length).toBeGreaterThan(10);
    expect(
      socleBadge({ agency_id: 1, override_of_id: 4 })?.hint.length,
    ).toBeGreaterThan(10);
  });
});

describe("canRestoreGroupVersion", () => {
  it("autorise le rétablissement sur une surcharge seulement", () => {
    expect(canRestoreGroupVersion({ agency_id: 2, override_of_id: 9 })).toBe(
      true,
    );
  });

  it("le refuse sur le socle et sur une ligne locale", () => {
    expect(canRestoreGroupVersion({ agency_id: null })).toBe(false);
    expect(canRestoreGroupVersion({ agency_id: 2, override_of_id: null })).toBe(
      false,
    );
    expect(canRestoreGroupVersion(null)).toBe(false);
  });
});

describe("findSocleRow", () => {
  const rows = [{ id: 2 }, { id: 20, override_of_id: 1 }];

  it("retrouve la version locale d'une fiche du groupe", () => {
    expect(findSocleRow(rows, 1)?.id).toBe(20);
    expect(findSocleRow(rows, 2)?.id).toBe(2);
  });

  it("ne renvoie rien pour une fiche absente", () => {
    expect(findSocleRow(rows, 7)).toBeUndefined();
    expect(findSocleRow(rows, null)).toBeUndefined();
  });
});
