import {
  canApply,
  correctionStatus,
  describeReport,
  groupTypes,
  type CorrectionReport,
} from "./corrections";

const empty: CorrectionReport = { removed: [], kept: [], entries: [], stock: [], notes: [] };

describe("corrections du superadministrateur", () => {
  it("dit chaque conséquence en clair", () => {
    const piece = { type: "invoice", label: "Facture", id: 1, reference: "FAC-1" };
    const lines = describeReport({
      removed: [piece],
      kept: [{ ...piece, label: "Paiement", reference: "PAY-1" }],
      entries: [
        { reference: "EC-1", action: "reversed", by: "EC-2", amount: 10 },
        { reference: "EC-3", action: "erased", by: null, amount: 10 },
      ],
      stock: [{ product: "Ciment", warehouse: "Dépôt", quantity: -3, on_hand: 2 }],
      notes: ["Note."],
    });
    expect(lines).toEqual([
      "Supprimé : facture FAC-1.",
      "Gardé, sans lien avec la pièce supprimée : paiement PAY-1.",
      "Écritures annulées par une écriture inverse : EC-1.",
      "Écritures effacées du journal : EC-3.",
      "Stock de Ciment (Dépôt) : −3, soit 2.",
      "Note.",
    ]);
    expect(describeReport(empty)).toEqual([]);
  });

  it("n'efface les écritures qu'avec un motif et la référence exacte", () => {
    expect(canApply("reverse", "", "", "FAC-1")).toBe(true);
    expect(canApply("erase", "", "FAC-1", "FAC-1")).toBe(false);
    expect(canApply("erase", "Doublon", "FAC-2", "FAC-1")).toBe(false);
    expect(canApply("erase", "Doublon", " FAC-1 ", "FAC-1")).toBe(true);
  });

  it("nomme les états et regroupe les types", () => {
    expect(correctionStatus("applied")).toBe("Imputé");
    expect(correctionStatus("draft")).toBe("Brouillon");
    expect(correctionStatus(null)).toBe("—");
    const type = { label: "", can_edit: false, accounting: false };
    expect(
      groupTypes([
        { ...type, key: "a", group: "X" },
        { ...type, key: "b", group: "Y" },
        { ...type, key: "c", group: "X" },
      ]).map(([name, list]) => [name, list.length]),
    ).toEqual([["X", 2], ["Y", 1]]);
  });
});
