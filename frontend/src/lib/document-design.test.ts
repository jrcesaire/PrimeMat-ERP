import {
  createBlock,
  createRow,
  fillText,
  findBlock,
  insertBlock,
  insertRow,
  mergeBlocks,
  moveBlock,
  moveRow,
  paletteBlock,
  removeBlock,
  removeRow,
  resizeColumns,
  setColumns,
  splitBlock,
  toggleZoneField,
  zoneShows,
  type Block,
  type Design,
  type Row,
} from "@/lib/document-design";

const row = (...cells: Block[][]): Row => {
  const made = createRow(cells.length);
  return { ...made, cells: made.cells.map((cell, i) => ({ ...cell, blocks: cells[i] })) };
};
const text = (value: string) => createBlock("text", { text: value });
const info = (...fields: string[]) => createBlock("info", { fields });

function make(): Design {
  return {
    version: 1,
    page: { margin_x: 36, margin_top: 30, margin_bottom: 36, color: "", repeat_header: false },
    header: [row([createBlock("logo")], [info("rccm", "ncc", "telephone")])],
    body: [row([text("a"), text("b"), text("c")]), row([createBlock("items")])],
    footer: [],
    shapes: [],
  };
}
const texts = (design: Design) => design.body[0].cells.map((c) => c.blocks.map((b) => b.text).join(""));

describe("colonnes", () => {
  it("va de 1 à 9 et ne perd aucun élément en réduisant", () => {
    const design = make();
    const id = design.body[0].id;
    const nine = setColumns(design, id, 12);
    expect(nine.body[0].cells).toHaveLength(9);
    const moved = moveBlock(nine, nine.body[0].cells[0].blocks[2].id, nine.body[0].cells[8].id, 0);
    expect(texts(setColumns(moved, id, 0))).toEqual(["abc"]);
  });

  it("garde la largeur totale et un minimum par colonne", () => {
    const made = createRow(3);
    const wide = resizeColumns(made, 0, 0.9);
    expect(wide.reduce((sum, cell) => sum + cell.width, 0)).toBeCloseTo(3);
    expect(wide[1].width).toBeCloseTo(0.15);
    expect(wide[2].width).toBe(1);
  });
});

describe("déplacements", () => {
  it("déplace un bloc dans sa colonne, vers le bas comme vers le haut", () => {
    const design = make();
    const [cell] = design.body[0].cells;
    const [a, , c] = cell.blocks;
    expect(texts(moveBlock(design, a.id, cell.id, 3))).toEqual(["bca"]);
    expect(texts(moveBlock(design, a.id, cell.id, 2))).toEqual(["bac"]);
    expect(texts(moveBlock(design, c.id, cell.id, 0))).toEqual(["cab"]);
    expect(moveBlock(design, a.id, cell.id, 1)).toBe(design);
  });

  it("garde le tableau des articles dans le corps, et unique", () => {
    const design = make();
    const items = design.body[1];
    const block = items.cells[0].blocks[0];
    expect(moveBlock(design, block.id, design.header[0].cells[0].id, 0)).toBe(design);
    expect(moveRow(design, items.id, "footer", 0)).toBe(design);
    expect(removeRow(design, items.id)).toBe(design);
    expect(removeBlock(design, block.id)).toBe(design);
  });

  it("déplace une rangée d'une zone à l'autre", () => {
    const design = make();
    const moved = moveRow(design, design.body[0].id, "footer", 0);
    expect(moved.footer[0].id).toBe(design.body[0].id);
    expect(moved.body).toHaveLength(1);
    expect(moveRow(design, design.body[0].id, "body", 2).body[1].id).toBe(design.body[0].id);
  });
});

describe("informations", () => {
  it("sépare puis regroupe un bloc", () => {
    const design = make();
    const block = design.header[0].cells[1].blocks[0];
    const split = splitBlock(design, block.id);
    expect(split.header[0].cells[1].blocks.map((b) => b.fields)).toEqual([["rccm"], ["ncc"], ["telephone"]]);
    expect(new Set(split.header[0].cells[1].blocks.map((b) => b.id)).size).toBe(3);
    const merged = mergeBlocks(split, block.id);
    expect(merged.header[0].cells[1].blocks.map((b) => b.fields)).toEqual([["rccm", "ncc", "telephone"]]);
  });

  it("coche et décoche une information de l'en-tête ou du pied", () => {
    const design = make();
    expect(zoneShows(toggleZoneField(design, "header", "ncc"), "header", "ncc")).toBe(false);
    const footer = toggleZoneField(design, "footer", "email");
    expect(zoneShows(footer, "footer", "email")).toBe(true);
    expect(toggleZoneField(footer, "footer", "email").footer[0].cells[0].blocks).toEqual([]);
  });

  it("remplit un texte comme le serveur", () => {
    const fields = { ville: "Abidjan", date: "01/01/2027", ncc: "" };
    expect(fillText("{ville}, le {date}", fields)).toBe("Abidjan, le 01/01/2027");
    expect(fillText("Avant\nNCC {ncc}\nAprès {autre}", fields)).toBe("Avant\nAprès {autre}");
  });
});

it("chaque élément de la palette donne un bloc neuf", () => {
  const first = paletteBlock("company")!;
  const second = paletteBlock("company")!;
  expect(first.id).not.toBe(second.id);
  expect(first.fields).not.toBe(second.fields);
  const design = insertBlock(make(), make().body[0].cells[0].id, 0, first);
  expect(findBlock(design, first.id)).toBeNull();
  expect(insertRow(make(), "body", 0, row([second])).body).toHaveLength(3);
});
