/** Tests du journal : libellés d'actions et paramètres de filtre. */
import {
  ACTION_LABELS,
  buildAuditParams,
  describeAction,
  endOfDayExclusive,
  periodError,
  startOfDay,
} from "./audit";

describe("describeAction", () => {
  it("traduit les actions connues", () => {
    expect(describeAction("agency.archive")).toBe("Établissement archivé");
    expect(describeAction("user.revoke")).toBe("Accès révoqué");
    expect(describeAction("product_availability.bulk")).toMatch(/en masse/);
  });

  it("laisse le code brut quand l'action est inconnue", () => {
    expect(describeAction("quelque.chose")).toBe("quelque.chose");
  });

  it("couvre toutes les actions écrites par les services", () => {
    for (const action of [
      "agency.create",
      "agency.update",
      "agency.members_add",
      "agency.members_remove",
      "agency.group_role",
      "product_availability.update",
    ]) {
      expect(ACTION_LABELS[action]).toBeTruthy();
    }
  });
});

describe("startOfDay / endOfDayExclusive", () => {
  it("place le début à minuit UTC", () => {
    expect(startOfDay("2026-12-04")).toBe("2026-12-04T00:00:00.000Z");
  });

  it("place la fin au lendemain (borne exclusive)", () => {
    expect(endOfDayExclusive("2026-12-04")).toBe("2026-12-05T00:00:00.000Z");
  });

  it("franchit correctement un changement de mois et d'année", () => {
    expect(endOfDayExclusive("2026-12-31")).toBe("2027-01-01T00:00:00.000Z");
    expect(endOfDayExclusive("2026-02-28")).toBe("2026-03-01T00:00:00.000Z");
  });

  it("renvoie null sur une valeur vide ou invalide", () => {
    expect(startOfDay("")).toBeNull();
    expect(startOfDay("pas-une-date")).toBeNull();
    expect(endOfDayExclusive("")).toBeNull();
  });
});

describe("buildAuditParams", () => {
  const base = {
    action: "",
    actor: "",
    entityType: "",
    from: "",
    to: "",
    page: 1,
  };

  it("n'envoie que la pagination quand aucun filtre n'est posé", () => {
    expect(buildAuditParams(base)).toEqual({ page: 1, page_size: 25 });
  });

  it("transmet les filtres renseignés", () => {
    expect(
      buildAuditParams({
        ...base,
        action: "user.revoke",
        actor: "  admin@abc ",
        entityType: "agency",
        page: 3,
      }),
    ).toEqual({
      page: 3,
      page_size: 25,
      action: "user.revoke",
      actor: "admin@abc",
      entity_type: "agency",
    });
  });

  it("convertit la période avec une fin inclusive", () => {
    expect(
      buildAuditParams({ ...base, from: "2026-12-01", to: "2026-12-04" }),
    ).toEqual({
      page: 1,
      page_size: 25,
      date_from: "2026-12-01T00:00:00.000Z",
      date_to: "2026-12-05T00:00:00.000Z",
    });
  });

  it("ne descend jamais sous la page 1", () => {
    expect(buildAuditParams({ ...base, page: 0 }).page).toBe(1);
  });
});

describe("periodError", () => {
  it("signale une période inversée", () => {
    expect(periodError("2026-12-10", "2026-12-01")).toMatch(/précède/);
  });

  it("accepte une période cohérente ou incomplète", () => {
    expect(periodError("2026-12-01", "2026-12-10")).toBeNull();
    expect(periodError("2026-12-01", "2026-12-01")).toBeNull();
    expect(periodError("", "2026-12-01")).toBeNull();
  });
});
