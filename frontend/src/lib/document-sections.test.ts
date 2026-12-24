import {
  documentSections,
  insertInSection,
  removeSectionedLine,
  sectionNames,
  sectionStarts,
} from "./document-sections";

const lines = [
  { key: 1 },
  { key: 2, section: "Gros œuvre" },
  { key: 3 },
  { key: 4, section: " " },
];

describe("sections de document", () => {
  it("regroupe les lignes et nomme une section sans titre", () => {
    expect(documentSections(lines).map((s) => [s.name, s.lines.map((l) => l.key)])).toEqual([
      [null, [1]],
      ["Gros œuvre", [2, 3]],
      ["Section 2", [4]],
    ]);
    expect([...sectionNames(lines).values()]).toEqual([
      null, "Gros œuvre", "Gros œuvre", "Section 2",
    ]);
  });

  it("retrouve les débuts de section depuis les titres enregistrés", () => {
    expect(sectionStarts([null, "A", "A", "B", null])).toEqual([
      undefined, "A", undefined, "B", undefined,
    ]);
  });

  it("garde le titre quand on retire la première ligne d'une section", () => {
    expect(removeSectionedLine(lines, 2)).toEqual([
      { key: 1 }, { key: 3, section: "Gros œuvre" }, { key: 4, section: " " },
    ]);
    // Dernière ligne de sa section : la section disparaît, la suivante reste.
    expect(removeSectionedLine([{ key: 1, section: "A" }, { key: 2, section: "B" }], 1)).toEqual([
      { key: 2, section: "B" },
    ]);
  });

  it("ajoute un produit à la fin de la section visée", () => {
    expect(insertInSection(lines, 2, { key: 9 }).map((l) => l.key)).toEqual([1, 2, 3, 9, 4]);
    expect(insertInSection(lines, 4, { key: 9 }).map((l) => l.key)).toEqual([1, 2, 3, 4, 9]);
  });
});
