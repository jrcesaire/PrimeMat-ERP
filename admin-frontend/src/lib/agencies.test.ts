/** Tests des règles d'affichage des établissements (logique pure). */
import {
  ARCHIVE_BLOCKER_MESSAGES,
  activeAgencyCount,
  agencyLabel,
  archiveBlocker,
  normalizeShortCode,
  shortCodeError,
  sortAgencies,
} from "./agencies";
import type { AgencyAdmin } from "./types";

const agency = (over: Partial<AgencyAdmin>): AgencyAdmin =>
  ({
    id: 1,
    company_id: 1,
    name: "Yopougon",
    is_headquarters: false,
    is_active: true,
    is_archived: false,
    agency_ids: [],
    user_count: 0,
    ...over,
  }) as AgencyAdmin;

describe("shortCodeError", () => {
  it("exige un code", () => {
    expect(shortCodeError("")).toMatch(/obligatoire/);
    expect(shortCodeError("   ")).toMatch(/obligatoire/);
  });

  it("exige exactement 3 caractères", () => {
    expect(shortCodeError("YO")).toMatch(/3 lettres ou chiffres/);
    expect(shortCodeError("YOP")).toBeNull();
    expect(shortCodeError("YOPO")).toMatch(/3 lettres ou chiffres/);
  });

  it("accepte lettres et chiffres", () => {
    expect(shortCodeError("A1B")).toBeNull();
    expect(shortCodeError("ab2")).toBeNull();
  });

  it("refuse les séparateurs", () => {
    expect(shortCodeError("Y-P")).toMatch(/3 lettres ou chiffres/);
  });
});

describe("normalizeShortCode", () => {
  it("met en majuscules et supprime les espaces", () => {
    expect(normalizeShortCode(" yop ")).toBe("YOP");
  });
});

describe("archiveBlocker", () => {
  it("signale un site déjà archivé", () => {
    expect(archiveBlocker(agency({ is_archived: true }), 3)).toBe("already_archived");
  });

  it("protège le siège", () => {
    expect(archiveBlocker(agency({ is_headquarters: true }), 3)).toBe("headquarters");
  });

  it("protège le dernier site actif", () => {
    expect(archiveBlocker(agency({}), 1)).toBe("last_active");
  });

  it("autorise l'archivage d'un site secondaire quand d'autres restent", () => {
    expect(archiveBlocker(agency({}), 2)).toBeNull();
  });

  it("fournit un message pour chaque refus", () => {
    for (const key of ["already_archived", "headquarters", "last_active"] as const) {
      expect(ARCHIVE_BLOCKER_MESSAGES[key]).toBeTruthy();
    }
  });
});

describe("agencyLabel", () => {
  it("préfixe par le code court", () => {
    expect(agencyLabel({ name: "Yopougon", short_code: "YOP" })).toBe("YOP · Yopougon");
  });

  it("se passe du code s'il est absent", () => {
    expect(agencyLabel({ name: "Yopougon", short_code: null })).toBe("Yopougon");
  });
});

describe("activeAgencyCount", () => {
  it("ignore les sites archivés et désactivés", () => {
    expect(
      activeAgencyCount([
        agency({ id: 1 }),
        agency({ id: 2, is_archived: true }),
        agency({ id: 3, is_active: false }),
      ]),
    ).toBe(1);
  });
});

describe("sortAgencies", () => {
  it("place le siège en premier puis l'ordre alphabétique", () => {
    const sorted = sortAgencies([
      agency({ id: 1, name: "Bingerville" }),
      agency({ id: 2, name: "Cocody", is_headquarters: true }),
      agency({ id: 3, name: "Abobo" }),
    ]);
    expect(sorted.map((item) => item.name)).toEqual(["Cocody", "Abobo", "Bingerville"]);
  });

  it("relègue les sites archivés", () => {
    const sorted = sortAgencies([
      agency({ id: 1, name: "Archive", is_archived: true }),
      agency({ id: 2, name: "Actif" }),
    ]);
    expect(sorted[0].name).toBe("Actif");
  });

  it("ne modifie pas la liste d'origine", () => {
    const list = [agency({ id: 1, name: "B" }), agency({ id: 2, name: "A" })];
    sortAgencies(list);
    expect(list.map((item) => item.name)).toEqual(["B", "A"]);
  });
});
