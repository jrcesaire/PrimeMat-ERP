import {
  authorInitial,
  authorLabel,
  formatHistoryValue,
  groupByDay,
  historyPath,
  isEmptyDiff,
  type HistoryEntry,
} from "./document-history";

const plain = (text: string) => text.replace(/[\u00a0\u202f]/g, " ");

const entry = (id: string, at: string): HistoryEntry => ({
  id, at, author: { name: "Awa K.", kind: "user" }, event: "updated", title: "a modifié le devis",
  details: [], changes: [], lines: [], reordered: false, note: null, steps: [],
});

describe("formatHistoryValue", () => {
  it("affiche chaque type dans un format lisible", () => {
    expect(plain(formatHistoryValue(2350000, "money", "XOF"))).toBe("2 350 000 XOF");
    expect(plain(formatHistoryValue(18, "percent", "XOF"))).toBe("18 %");
    expect(plain(formatHistoryValue(12.5, "number", "XOF"))).toBe("12,5");
    expect(formatHistoryValue("2026-12-28", "date", "XOF")).toBe("28/12/2026");
    expect(formatHistoryValue("Incluse", "money", "XOF")).toBe("Incluse");
  });

  it("distingue zéro et vide", () => {
    expect(plain(formatHistoryValue(0, "money", "XOF"))).toBe("0 XOF");
    expect(formatHistoryValue(null, "text", "XOF")).toBe("vide");
    expect(formatHistoryValue("", "text", "XOF")).toBe("vide");
  });
});

describe("auteur", () => {
  it("nomme l'utilisateur, le client, le système et l'inconnu", () => {
    expect(authorLabel({ name: "Awa K.", kind: "user" })).toBe("Awa K.");
    expect(authorLabel({ name: "M. Aké", kind: "client" })).toBe("M. Aké (client, en ligne)");
    expect(authorLabel({ name: null, kind: "system" })).toBe("Système");
    expect(authorLabel({ name: null, kind: "unknown" })).toBe("Auteur non enregistré");
    expect(authorInitial({ name: "awa", kind: "user" })).toBe("A");
    expect(authorInitial({ name: null, kind: "unknown" })).toBe("?");
  });
});

describe("groupByDay", () => {
  it("regroupe les jours sans changer l'ordre", () => {
    const days = groupByDay([
      entry("c", "2026-12-28T12:00:00.000Z"),
      entry("b", "2026-12-28T11:00:00.000Z"),
      entry("a", "2026-12-26T12:00:00.000Z"),
    ]);
    expect(days.map((d) => d.entries.map((e) => e.id))).toEqual([["c", "b"], ["a"]]);
    expect(days[0].day).toBe("28 décembre 2026");
  });
});

it("adresse et différence vide", () => {
  expect(historyPath("quote", 3)).toBe("/sales/quotes/3/history");
  expect(historyPath("invoice", 4)).toBe("/invoicing/invoices/4/history");
  expect(historyPath("order", 5)).toBe("/sales/orders/5/history");
  expect(historyPath("delivery", 6)).toBe("/delivery/notes/6/history");
  expect(historyPath("payment", 7)).toBe("/payments/payments/7/history");
  expect(isEmptyDiff(entry("a", "2026-12-26T12:00:00.000Z"))).toBe(true);
  expect(isEmptyDiff({ changes: [], lines: [], reordered: true })).toBe(false);
});
