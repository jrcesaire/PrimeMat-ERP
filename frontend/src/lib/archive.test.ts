import { isArchived, isRecordInUse, selectable } from "./archive";

describe("fiches archivées", () => {
  const rows = [
    { id: 1, status: "draft" },
    { id: 2, status: "archived" },
    { id: 3, is_active: true },
    { id: 4, is_active: false },
  ];

  it("reconnaît un produit ou un tiers archivé", () => {
    expect(rows.filter(isArchived).map((row) => row.id)).toEqual([2, 4]);
  });

  it("les retire du choix, sauf celle déjà retenue", () => {
    expect(selectable(rows).map((row) => row.id)).toEqual([1, 3]);
    expect(selectable(rows, 4).map((row) => row.id)).toEqual([1, 3, 4]);
  });

  it("ne propose l'archivage que si la fiche a servi", () => {
    const refusal = (code: string) => ({ response: { status: 409, data: { code } } });
    expect(isRecordInUse(refusal("record_in_use"))).toBe(true);
    expect(isRecordInUse(refusal("socle_readonly"))).toBe(false);
    expect(isRecordInUse(new Error("réseau"))).toBe(false);
  });
});
