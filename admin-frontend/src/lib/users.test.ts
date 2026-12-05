/** Tests des filtres de la liste des comptes (logique pure). */
import {
  EMPTY_FILTERS,
  PAGE_SIZE,
  buildUserHref,
  displayName,
  hasActiveFilters,
  initials,
  pageCount,
  parseUserFilters,
  toApiParams,
} from "./users";

describe("parseUserFilters", () => {
  it("rend les valeurs par défaut sur une URL vide", () => {
    expect(parseUserFilters(new URLSearchParams())).toEqual(EMPTY_FILTERS);
  });

  it("lit chaque filtre", () => {
    const filters = parseUserFilters(
      new URLSearchParams(
        "q=awa&statut=actif&sans_role=1&jamais_connecte=true&role=3&etablissement=2&page=4",
      ),
    );
    expect(filters).toEqual({
      q: "awa",
      statut: "actif",
      sansRole: true,
      jamaisConnecte: true,
      roleId: 3,
      agencyId: 2,
      page: 4,
    });
  });

  it("ignore un statut inconnu", () => {
    expect(parseUserFilters(new URLSearchParams("statut=nimporte")).statut).toBe("tous");
  });

  it("ignore une page ou un identifiant invalide", () => {
    const filters = parseUserFilters(
      new URLSearchParams("page=0&role=abc&etablissement=-2"),
    );
    expect(filters.page).toBe(1);
    expect(filters.roleId).toBeNull();
    expect(filters.agencyId).toBeNull();
  });

  it("accepte un objet de recherche Next.js (valeurs multiples)", () => {
    const filters = parseUserFilters({ q: ["awa", "kone"], statut: "suspendu" });
    expect(filters.q).toBe("awa");
    expect(filters.statut).toBe("suspendu");
  });

  it("nettoie les espaces de la recherche", () => {
    expect(parseUserFilters(new URLSearchParams("q=%20%20awa%20")).q).toBe("awa");
  });
});

describe("toApiParams", () => {
  it("pagine avec la taille de page de l'écran", () => {
    const params = toApiParams({ ...EMPTY_FILTERS, page: 3 });
    expect(params.skip).toBe(2 * PAGE_SIZE);
    expect(params.limit).toBe(PAGE_SIZE);
  });

  it("ne transmet pas les filtres inactifs", () => {
    const params = toApiParams(EMPTY_FILTERS);
    expect(params).not.toHaveProperty("q");
    expect(params).not.toHaveProperty("is_active");
    expect(params).not.toHaveProperty("without_role");
  });

  it("traduit le statut en booléen d'API", () => {
    expect(toApiParams({ ...EMPTY_FILTERS, statut: "actif" }).is_active).toBe(true);
    expect(toApiParams({ ...EMPTY_FILTERS, statut: "suspendu" }).is_active).toBe(false);
  });

  it("transmet les drapeaux et les identifiants", () => {
    const params = toApiParams({
      ...EMPTY_FILTERS,
      sansRole: true,
      jamaisConnecte: true,
      roleId: 7,
      agencyId: 2,
    });
    expect(params.without_role).toBe(true);
    expect(params.never_connected).toBe(true);
    expect(params.role_id).toBe(7);
    expect(params.agency_id).toBe(2);
  });
});

describe("buildUserHref", () => {
  it("renvoie la route nue sans filtre", () => {
    expect(buildUserHref(EMPTY_FILTERS)).toBe("/console/utilisateurs");
  });

  it("conserve les filtres existants", () => {
    const href = buildUserHref({ ...EMPTY_FILTERS, q: "awa", statut: "actif" });
    expect(href).toContain("q=awa");
    expect(href).toContain("statut=actif");
  });

  it("ramène à la page 1 quand un filtre change", () => {
    const href = buildUserHref({ ...EMPTY_FILTERS, page: 5 }, { q: "kone" });
    expect(href).not.toContain("page=");
    expect(href).toContain("q=kone");
  });

  it("conserve la page quand seule la page change", () => {
    const href = buildUserHref({ ...EMPTY_FILTERS, q: "awa" }, { page: 3 });
    expect(href).toContain("page=3");
    expect(href).toContain("q=awa");
  });

  it("supprime un filtre remis à zéro", () => {
    const href = buildUserHref(
      { ...EMPTY_FILTERS, q: "awa", roleId: 4 },
      { roleId: null },
    );
    expect(href).not.toContain("role=");
    expect(href).toContain("q=awa");
  });
});

describe("hasActiveFilters", () => {
  it("faux sans filtre", () => {
    expect(hasActiveFilters(EMPTY_FILTERS)).toBe(false);
  });

  it("vrai dès qu'un filtre est posé", () => {
    expect(hasActiveFilters({ ...EMPTY_FILTERS, sansRole: true })).toBe(true);
    expect(hasActiveFilters({ ...EMPTY_FILTERS, statut: "suspendu" })).toBe(true);
  });
});

describe("pageCount", () => {
  it("au moins une page", () => {
    expect(pageCount(0)).toBe(1);
  });

  it("arrondit au supérieur", () => {
    expect(pageCount(PAGE_SIZE + 1)).toBe(2);
  });
});

describe("affichage", () => {
  it("initiales", () => {
    expect(initials("Awa", "Koné")).toBe("AK");
    expect(initials("", "")).toBe("?");
  });

  it("nom complet sans espace superflu", () => {
    expect(displayName("Awa", "Koné")).toBe("Awa Koné");
    expect(displayName("Awa", "")).toBe("Awa");
  });
});
