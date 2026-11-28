/**
 * Tests de la logique de tableau (lot L1).
 */
import {
  buildQueryString,
  clampPage,
  compareValues,
  nextSort,
  NO_SORT,
  pageCountOf,
  parseSortParam,
  sortRows,
  sortToParam,
} from "./table";

describe("compareValues", () => {
  it("classe les nombres", () => {
    expect(compareValues(2, 10)).toBeLessThan(0);
    expect(compareValues(10, 2)).toBeGreaterThan(0);
  });

  it("classe les dates ISO chronologiquement", () => {
    expect(compareValues("2026-01-02", "2026-01-10")).toBeLessThan(0);
  });

  it("classe les textes en français, accents compris", () => {
    expect(compareValues("Ébène", "Erable")).toBeLessThan(0);
  });

  it("place les valeurs vides en dernier", () => {
    expect(compareValues(null, "a")).toBeGreaterThan(0);
    expect(compareValues("a", undefined)).toBeLessThan(0);
    expect(compareValues(null, undefined)).toBe(0);
  });

  it("compare deux nombres sous forme de texte avec numeric", () => {
    expect(compareValues("FAC-2", "FAC-10")).toBeLessThan(0);
  });
});

describe("sortRows", () => {
  const rows = [
    { reference: "FAC-3", total: 30 },
    { reference: "FAC-1", total: 10 },
    { reference: "FAC-2", total: 20 },
  ];
  const accessor = (row: (typeof rows)[number], key: string) =>
    (row as Record<string, unknown>)[key];

  it("ne modifie pas le tableau d'origine", () => {
    const copy = [...rows];
    sortRows(rows, { key: "total", direction: "asc" }, accessor);
    expect(rows).toEqual(copy);
  });

  it("trie en ordre croissant", () => {
    const sorted = sortRows(rows, { key: "total", direction: "asc" }, accessor);
    expect(sorted.map((r) => r.total)).toEqual([10, 20, 30]);
  });

  it("trie en ordre décroissant", () => {
    const sorted = sortRows(rows, { key: "total", direction: "desc" }, accessor);
    expect(sorted.map((r) => r.total)).toEqual([30, 20, 10]);
  });

  it("renvoie l'ordre initial sans tri", () => {
    expect(sortRows(rows, NO_SORT, accessor)).toEqual(rows);
  });
});

describe("nextSort", () => {
  it("passe de croissant à décroissant", () => {
    expect(nextSort({ key: "date", direction: "asc" }, "date")).toEqual({
      key: "date",
      direction: "desc",
    });
  });

  it("annule le tri après décroissant", () => {
    expect(nextSort({ key: "date", direction: "desc" }, "date")).toEqual(NO_SORT);
  });

  it("repart en croissant sur une autre colonne", () => {
    expect(nextSort({ key: "date", direction: "desc" }, "reference")).toEqual({
      key: "reference",
      direction: "asc",
    });
  });
});

describe("pagination", () => {
  it("calcule le nombre de pages", () => {
    expect(pageCountOf(0, 10)).toBe(1);
    expect(pageCountOf(1, 10)).toBe(1);
    expect(pageCountOf(25, 10)).toBe(3);
  });

  it("borne la page demandée", () => {
    expect(clampPage(0, 3)).toBe(1);
    expect(clampPage(2, 3)).toBe(2);
    expect(clampPage(9, 3)).toBe(3);
    expect(clampPage(Number.NaN, 3)).toBe(1);
  });
});

describe("buildQueryString", () => {
  it("omet les valeurs vides", () => {
    expect(buildQueryString({ page: 1, q: "", sort: null, limit: undefined })).toBe("page=1");
  });

  it("encode les valeurs", () => {
    expect(buildQueryString({ q: "tôle bac" })).toBe("q=t%C3%B4le+bac");
  });
});

describe("sérialisation du tri", () => {
  it("sérialise et relit un tri", () => {
    const param = sortToParam({ key: "reference", direction: "desc" });
    expect(param).toBe("reference:desc");
    expect(parseSortParam(param)).toEqual({ key: "reference", direction: "desc" });
  });

  it("tolère une valeur absente ou invalide", () => {
    expect(parseSortParam(null)).toEqual(NO_SORT);
    expect(parseSortParam("reference")).toEqual({ key: "reference", direction: "asc" });
  });

  it("ne sérialise rien sans tri", () => {
    expect(sortToParam(NO_SORT)).toBeNull();
  });
});
