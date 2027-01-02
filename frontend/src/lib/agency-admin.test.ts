/**
 * Tests de l'administration des établissements (logique pure).
 */
import {
  agencyPayload,
  agencyToDraft,
  assignmentDiff,
  EMPTY_AGENCY_DRAFT,
  toggleId,
  validateAgencyDraft,
} from "./agency-admin";
import type { Agency } from "./types";

const agency: Agency = {
  id: 2,
  company_id: 1,
  name: "Yopougon",
  code: "AG-02",
  short_code: "YOP",
  address: { city: "Abidjan" },
  phone: "+22501020304",
  email: "yop@abc.com",
  is_active: true,
  is_headquarters: false,
  created_at: "2026-12-02T09:00:00",
  updated_at: "2026-12-02T09:00:00",
};

describe("agencyToDraft", () => {
  it("extrait la ville de l'adresse", () => {
    const draft = agencyToDraft(agency);
    expect(draft.city).toBe("Abidjan");
    expect(draft.name).toBe("Yopougon");
    expect(draft.is_active).toBe(true);
  });

  it("reprend le code de numérotation", () => {
    expect(agencyToDraft(agency).short_code).toBe("YOP");
  });

  it("accepte la clé française « ville »", () => {
    const draft = agencyToDraft({ ...agency, address: { ville: "Bouaké" } });
    expect(draft.city).toBe("Bouaké");
  });

  it("retourne un brouillon vide sans fiche", () => {
    expect(agencyToDraft(null)).toEqual(EMPTY_AGENCY_DRAFT);
  });
});

describe("validateAgencyDraft", () => {
  it("exige un nom", () => {
    expect(validateAgencyDraft({ ...EMPTY_AGENCY_DRAFT }).name).toBeTruthy();
  });

  it("refuse un code trop court", () => {
    const errors = validateAgencyDraft({
      ...EMPTY_AGENCY_DRAFT,
      name: "Site",
      short_code: "YOP",
      code: "A",
    });
    expect(errors.code).toBeTruthy();
  });

  it("exige un code de numérotation de 3 caractères", () => {
    const errors = validateAgencyDraft({
      ...EMPTY_AGENCY_DRAFT,
      name: "Site",
      short_code: "YO",
    });
    expect(errors.short_code).toBeTruthy();
    expect(
      validateAgencyDraft({
        ...EMPTY_AGENCY_DRAFT,
        name: "Site",
        short_code: "YOP",
      }).short_code,
    ).toBeUndefined();
  });

  it("refuse un e-mail invalide", () => {
    const errors = validateAgencyDraft({
      ...EMPTY_AGENCY_DRAFT,
      name: "Site",
      short_code: "YOP",
      email: "pas-un-email",
    });
    expect(errors.email).toBeTruthy();
  });

  it("accepte un brouillon valide", () => {
    expect(validateAgencyDraft(agencyToDraft(agency))).toEqual({});
  });
});

describe("agencyPayload", () => {
  it("reconstruit l'adresse et omet les champs vides", () => {
    const payload = agencyPayload({
      name: "  Cocody  ",
      code: "",
      short_code: "coc",
      street: " ",
      city: " Abidjan ",
      phone: "",
      email: "a@b.ci",
      is_active: false,
    });
    expect(payload.name).toBe("Cocody");
    expect(payload.code).toBeNull();
    expect(payload.short_code).toBe("COC");
    expect(payload.address).toEqual({ city: "Abidjan" });
    const draft = agencyToDraft({ ...agency, address: { street: "Rue 12", city: "Abidjan" } });
    expect(agencyPayload(draft).address).toEqual({ street: "Rue 12", city: "Abidjan" });
    expect(payload.is_active).toBe(false);
  });
});

describe("toggleId et assignmentDiff", () => {
  it("bascule un identifiant", () => {
    expect(toggleId([1, 2], 3)).toEqual([1, 2, 3]);
    expect(toggleId([1, 2, 3], 2)).toEqual([1, 3]);
  });

  it("calcule les ajouts et retraits", () => {
    expect(assignmentDiff([1, 2], [2, 3])).toEqual({ toAdd: [3], toRemove: [1] });
  });

  it("ne signale rien quand l'ensemble est stable", () => {
    expect(assignmentDiff([1, 2], [2, 1])).toEqual({ toAdd: [], toRemove: [] });
  });
});
