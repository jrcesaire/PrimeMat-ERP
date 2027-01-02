/**
 * Modèle de devis dessiné dans l'éditeur : types et opérations.
 *
 * Même schéma que `backend/app/core/documents/design.py`. Chaque opération rend
 * un nouveau modèle, ou **le même objet** quand elle est impossible : l'appelant
 * sait ainsi que rien n'a changé.
 */
import type { Shape } from "@/lib/drawing";

export const PAGE_WIDTH = 794;
export const PAGE_HEIGHT = 1123;
export const MAX_COLUMNS = 9;

export type Zone = "header" | "body" | "footer";
export const ZONES: Zone[] = ["header", "body", "footer"];

export type BlockType =
  | "logo"
  | "image"
  | "text"
  | "info"
  | "pair"
  | "items"
  | "totals"
  | "signature"
  | "terms"
  | "line"
  | "space"
  | "qr";

export interface ItemColumn {
  key: "number" | "name" | "quantity" | "price" | "amount";
  label: string;
  width: number;
  shown: boolean;
}

export interface Block {
  id: string;
  type: BlockType;
  size: number;
  color: string;
  bold: boolean;
  caps: boolean;
  text: string;
  label: string;
  label_color: string;
  fields: string[];
  prefixes: boolean;
  inline: boolean;
  width: number;
  height: number;
  thickness: number;
  dash: boolean;
  src: string;
  columns: ItemColumn[];
  fill: string;
  head_fill: string;
  head_color: string;
  line_color: string;
}

export interface Cell {
  id: string;
  width: number;
  align: "left" | "center" | "right";
  valign: "top" | "middle" | "bottom";
  blocks: Block[];
}

export interface Row {
  id: string;
  cells: Cell[];
  gap: number;
  before: number;
  padding: number;
  fill: string;
  bleed: boolean;
}

export interface Design {
  version: 1;
  page: {
    margin_x: number;
    margin_top: number;
    margin_bottom: number;
    color: string;
    repeat_header: boolean;
  };
  header: Row[];
  body: Row[];
  footer: Row[];
  shapes: Shape[];
}

export interface DesignField {
  key: string;
  label: string;
  prefix: string;
  group: "company" | "payment" | "branch" | "client" | "quote";
}

export interface DesignItem {
  kind: "line" | "section" | "subtotal";
  name: string;
  number?: string;
  variant?: string;
  details?: string[];
  quantity?: string;
  unit?: string;
  price?: string;
  amount?: string;
}

/** Devis d'exemple préparé par le serveur, comme à l'impression. */
export interface DesignValues {
  fields: Record<string, string>;
  items: DesignItem[];
  totals: [string, string][];
  terms: string;
  logo: string;
  /** QR de paiement : image en data URL, vide si aucun. */
  qr: string;
  monogram: string;
}

/** Identifiant court, unique dans un modèle. */
export function newId(): string {
  return `e${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}`;
}

// --------------------------------------------------------------------------- //
// Éléments à déposer
// --------------------------------------------------------------------------- //
const BLOCK_DEFAULTS: Omit<Block, "id" | "type"> = {
  size: 12,
  color: "",
  bold: false,
  caps: false,
  text: "",
  label: "",
  label_color: "",
  fields: [],
  prefixes: true,
  inline: false,
  width: 200,
  height: 20,
  thickness: 1,
  dash: false,
  src: "",
  columns: [],
  fill: "",
  head_fill: "",
  head_color: "",
  line_color: "#c9d0da",
};

export function createBlock(type: BlockType, props: Partial<Block> = {}): Block {
  return { ...structuredClone(BLOCK_DEFAULTS), ...structuredClone(props), id: newId(), type };
}

export interface PaletteItem {
  key: string;
  label: string;
  type: BlockType;
  props?: Partial<Block>;
}

/** Éléments proposés à gauche de la page. Le tableau des articles est unique. */
export const PALETTE: { title: string; items: PaletteItem[] }[] = [
  {
    title: "Entreprise",
    items: [
      { key: "logo", label: "Logo", type: "logo" },
      {
        key: "slogan",
        label: "Slogan",
        type: "info",
        props: { fields: ["slogan"], bold: true },
      },
      {
        key: "company",
        label: "Bloc entreprise",
        type: "info",
        props: { fields: ["rccm", "ncc", "adresse", "telephone", "email"], size: 11 },
      },
      {
        key: "branch",
        label: "Succursale",
        type: "info",
        props: {
          fields: ["succursale", "succursale_adresse", "succursale_telephone", "succursale_email"],
          inline: true,
          size: 10.5,
        },
      },
    ],
  },
  {
    title: "Paiement",
    items: [
      {
        key: "bank",
        label: "Banque (RIB)",
        type: "pair",
        props: {
          label: "Informations bancaires",
          fields: ["banque", "titulaire", "rib", "iban", "swift"],
        },
      },
      {
        key: "mobile",
        label: "Mobile money",
        type: "pair",
        props: { label: "Mobile money", fields: ["mobile_money"], prefixes: false },
      },
      {
        key: "qr",
        label: "QR de paiement",
        type: "qr",
        props: { label: "Scannez pour payer", size: 10, width: 100 },
      },
    ],
  },
  {
    title: "Devis",
    items: [
      {
        key: "title",
        label: "Titre et numéro",
        type: "text",
        props: { text: "Devis {numero}", size: 24, bold: true },
      },
      {
        key: "client",
        label: "Client",
        type: "info",
        props: { fields: ["client", "client_adresse", "client_telephone"] },
      },
      {
        key: "date",
        label: "Date du devis",
        type: "pair",
        props: { label: "Date du devis", fields: ["date"] },
      },
      {
        key: "validity",
        label: "Fin de validité",
        type: "pair",
        props: { label: "Valable jusqu'au", fields: ["validite"] },
      },
      {
        key: "seller",
        label: "Contact commercial",
        type: "pair",
        props: {
          label: "Votre contact",
          fields: ["commercial", "commercial_telephone"],
          prefixes: false,
        },
      },
      { key: "totals", label: "Totaux", type: "totals" },
      {
        key: "words",
        label: "Montant en lettres",
        type: "pair",
        props: {
          label: "Arrêté le présent devis à la somme de :",
          fields: ["montant_lettres"],
          bold: true,
        },
      },
      {
        key: "signature",
        label: "Signature",
        type: "signature",
        props: { text: "{ville}, le {date}", label: "Signature et cachet", height: 50 },
      },
      {
        key: "terms",
        label: "Conditions de vente",
        type: "terms",
        props: { label: "Conditions générales de vente", size: 11 },
      },
    ],
  },
  {
    title: "Mise en page",
    items: [
      { key: "text", label: "Texte libre", type: "text", props: { text: "Votre texte" } },
      { key: "image", label: "Image", type: "image" },
      { key: "line", label: "Trait de séparation", type: "line" },
      { key: "space", label: "Espace vide", type: "space" },
    ],
  },
];

export function paletteBlock(key: string): Block | null {
  const item = PALETTE.flatMap((group) => group.items).find((entry) => entry.key === key);
  return item ? createBlock(item.type, item.props) : null;
}

const TYPE_LABELS: Record<BlockType, string> = {
  logo: "Logo",
  image: "Image",
  text: "Texte",
  info: "Informations",
  pair: "Titre et valeur",
  items: "Tableau des articles",
  totals: "Totaux",
  signature: "Signature",
  terms: "Conditions de vente",
  line: "Trait de séparation",
  space: "Espace vide",
  qr: "QR de paiement",
};

export const blockLabel = (block: Block): string => TYPE_LABELS[block.type];

// --------------------------------------------------------------------------- //
// Lecture
// --------------------------------------------------------------------------- //
export interface RowPlace {
  zone: Zone;
  index: number;
  row: Row;
}

export function findRow(design: Design, rowId: string): RowPlace | null {
  for (const zone of ZONES) {
    const index = design[zone].findIndex((row) => row.id === rowId);
    if (index >= 0) return { zone, index, row: design[zone][index] };
  }
  return null;
}

export interface BlockPlace extends RowPlace {
  cell: Cell;
  blockIndex: number;
  block: Block;
}

export function findBlock(design: Design, blockId: string): BlockPlace | null {
  for (const zone of ZONES) {
    for (const [index, row] of design[zone].entries()) {
      for (const cell of row.cells) {
        const blockIndex = cell.blocks.findIndex((block) => block.id === blockId);
        if (blockIndex >= 0) {
          return { zone, index, row, cell, blockIndex, block: cell.blocks[blockIndex] };
        }
      }
    }
  }
  return null;
}

const zoneOfCell = (design: Design, cellId: string): Zone | undefined =>
  ZONES.find((zone) => design[zone].some((row) => row.cells.some((cell) => cell.id === cellId)));

const holdsItems = (row: Row): boolean =>
  row.cells.some((cell) => cell.blocks.some((block) => block.type === "items"));

/** Le tableau des articles ne se retire pas : un devis sans articles n'a pas de sens. */
export const isRowRemovable = (row: Row): boolean => !holdsItems(row);

/** Couleurs déjà employées, pour rester cohérent d'un élément à l'autre. */
export function usedColors(design: Design): string[] {
  const found = new Set<string>();
  const add = (...colors: string[]) => colors.forEach((c) => c && found.add(c.toLowerCase()));
  add(design.page.color);
  for (const zone of ZONES) {
    for (const row of design[zone]) {
      add(row.fill);
      for (const block of row.cells.flatMap((cell) => cell.blocks)) {
        add(block.color, block.label_color, block.fill, block.head_fill, block.head_color);
      }
    }
  }
  for (const shape of design.shapes) add(shape.fill, shape.stroke);
  return [...found].slice(0, 12);
}

// --------------------------------------------------------------------------- //
// Écriture
// --------------------------------------------------------------------------- //
function mapRows(design: Design, change: (row: Row) => Row): Design {
  const next = { ...design };
  for (const zone of ZONES) next[zone] = design[zone].map(change);
  return next;
}

const mapCells = (design: Design, change: (cell: Cell) => Cell): Design =>
  mapRows(design, (row) => ({ ...row, cells: row.cells.map(change) }));

export const updateRow = (design: Design, rowId: string, patch: Partial<Row>): Design =>
  mapRows(design, (row) => (row.id === rowId ? { ...row, ...patch } : row));

export const updateCell = (design: Design, cellId: string, patch: Partial<Cell>): Design =>
  mapCells(design, (cell) => (cell.id === cellId ? { ...cell, ...patch } : cell));

export const updateBlock = (design: Design, blockId: string, patch: Partial<Block>): Design =>
  mapCells(design, (cell) =>
    cell.blocks.some((block) => block.id === blockId)
      ? {
          ...cell,
          blocks: cell.blocks.map((b) => (b.id === blockId ? { ...b, ...patch } : b)),
        }
      : cell,
  );

const newCell = (width = 1): Cell => ({
  id: newId(),
  width,
  align: "left",
  valign: "top",
  blocks: [],
});

export const createRow = (columns = 1): Row => ({
  id: newId(),
  cells: Array.from({ length: columns }, () => newCell()),
  gap: 16,
  before: 12,
  padding: 0,
  fill: "",
  bleed: false,
});

export function insertRow(design: Design, zone: Zone, index: number, row: Row): Design {
  if (zone !== "body" && holdsItems(row)) return design;
  const rows = [...design[zone]];
  rows.splice(index, 0, row);
  return { ...design, [zone]: rows };
}

export function removeRow(design: Design, rowId: string): Design {
  const place = findRow(design, rowId);
  if (!place || holdsItems(place.row)) return design;
  return { ...design, [place.zone]: design[place.zone].filter((row) => row.id !== rowId) };
}

/** `index` : position visée avant le retrait de la rangée déplacée. */
export function moveRow(design: Design, rowId: string, zone: Zone, index: number): Design {
  const place = findRow(design, rowId);
  if (!place || (zone !== "body" && holdsItems(place.row))) return design;
  const target = zone === place.zone && index > place.index ? index - 1 : index;
  if (zone === place.zone && target === place.index) return design;
  const without = {
    ...design,
    [place.zone]: design[place.zone].filter((row) => row.id !== rowId),
  };
  return insertRow(without, zone, target, place.row);
}

/** De 1 à 9 colonnes. En retirer replie leur contenu dans la dernière gardée. */
export function setColumns(design: Design, rowId: string, count: number): Design {
  const place = findRow(design, rowId);
  const wanted = Math.min(MAX_COLUMNS, Math.max(1, Math.round(count)));
  if (!place || place.row.cells.length === wanted) return design;
  const { cells } = place.row;
  if (wanted > cells.length) {
    const average = cells.reduce((sum, cell) => sum + cell.width, 0) / cells.length;
    const added = Array.from({ length: wanted - cells.length }, () => newCell(average));
    return updateRow(design, rowId, { cells: [...cells, ...added] });
  }
  const kept = cells.slice(0, wanted);
  const folded = cells.slice(wanted).flatMap((cell) => cell.blocks);
  kept[wanted - 1] = { ...kept[wanted - 1], blocks: [...kept[wanted - 1].blocks, ...folded] };
  return updateRow(design, rowId, { cells: kept });
}

/** Déplace le bord entre la colonne `index` et la suivante, en part de rangée. */
export function resizeColumns(row: Row, index: number, delta: number): Cell[] {
  const total = row.cells.reduce((sum, cell) => sum + cell.width, 0);
  const pair = row.cells[index].width + row.cells[index + 1].width;
  const least = Math.min(total * 0.05, pair / 2);
  const left = Math.min(pair - least, Math.max(least, row.cells[index].width + delta * total));
  return row.cells.map((cell, i) =>
    i === index
      ? { ...cell, width: left }
      : i === index + 1
        ? { ...cell, width: pair - left }
        : cell,
  );
}

export function insertBlock(design: Design, cellId: string, index: number, block: Block): Design {
  const zone = zoneOfCell(design, cellId);
  if (!zone || (block.type === "items" && zone !== "body")) return design;
  return mapCells(design, (cell) => {
    if (cell.id !== cellId) return cell;
    const blocks = [...cell.blocks];
    blocks.splice(index, 0, block);
    return { ...cell, blocks };
  });
}

export function removeBlock(design: Design, blockId: string): Design {
  const place = findBlock(design, blockId);
  if (!place || place.block.type === "items") return design;
  return updateCell(design, place.cell.id, {
    blocks: place.cell.blocks.filter((block) => block.id !== blockId),
  });
}

/** `index` : position visée avant le retrait du bloc déplacé. */
export function moveBlock(design: Design, blockId: string, cellId: string, index: number): Design {
  const place = findBlock(design, blockId);
  const zone = zoneOfCell(design, cellId);
  if (!place || !zone || (place.block.type === "items" && zone !== "body")) return design;
  const same = place.cell.id === cellId;
  const target = same && index > place.blockIndex ? index - 1 : index;
  if (same && target === place.blockIndex) return design;
  const without = updateCell(design, place.cell.id, {
    blocks: place.cell.blocks.filter((block) => block.id !== blockId),
  });
  return insertBlock(without, cellId, target, place.block);
}

/** Sépare un bloc d'informations : une information par bloc, déplaçable seule. */
export function splitBlock(design: Design, blockId: string): Design {
  const place = findBlock(design, blockId);
  if (!place || place.block.type !== "info" || place.block.fields.length < 2) return design;
  const pieces = place.block.fields.map((field, i) => ({
    ...place.block,
    id: i ? newId() : place.block.id,
    fields: [field],
  }));
  const blocks = [...place.cell.blocks];
  blocks.splice(place.blockIndex, 1, ...pieces);
  return updateCell(design, place.cell.id, { blocks });
}

/** Regroupe un bloc d'informations avec ceux qui le touchent dans sa colonne. */
export function mergeBlocks(design: Design, blockId: string): Design {
  const place = findBlock(design, blockId);
  if (!place || place.block.type !== "info") return design;
  const { blocks } = place.cell;
  let first = place.blockIndex;
  let last = place.blockIndex;
  while (blocks[first - 1]?.type === "info") first -= 1;
  while (blocks[last + 1]?.type === "info") last += 1;
  if (first === last) return design;
  const fields = [...new Set(blocks.slice(first, last + 1).flatMap((block) => block.fields))];
  const next = [...blocks];
  next.splice(first, last - first + 1, { ...place.block, fields });
  return updateCell(design, place.cell.id, { blocks: next });
}

const zoneBlocks = (design: Design, zone: Zone): Block[] =>
  design[zone].flatMap((row) => row.cells.flatMap((cell) => cell.blocks));

export const zoneShows = (design: Design, zone: Zone, field: string): boolean =>
  zoneBlocks(design, zone).some((block) => block.fields.includes(field));

/** Affiche ou retire une information de l'en-tête ou du pied de page. */
export function toggleZoneField(design: Design, zone: Zone, field: string): Design {
  if (zoneShows(design, zone, field)) {
    return {
      ...design,
      [zone]: design[zone].map((row) => ({
        ...row,
        cells: row.cells.map((cell) => ({
          ...cell,
          blocks: cell.blocks
            .map((block) =>
              block.fields.includes(field)
                ? { ...block, fields: block.fields.filter((key) => key !== field) }
                : block,
            )
            .filter((block) => block.fields.length || !["info", "pair"].includes(block.type)),
        })),
      })),
    };
  }
  const blocks = zoneBlocks(design, zone).filter((block) => block.type === "info");
  const host = blocks.sort((a, b) => b.fields.length - a.fields.length)[0];
  if (host) return updateBlock(design, host.id, { fields: [...host.fields, field] });
  const row = createRow();
  row.cells[0].blocks = [createBlock("info", { fields: [field], size: 11 })];
  return insertRow(design, zone, design[zone].length, row);
}

// --------------------------------------------------------------------------- //
// Textes — mêmes règles que `fill_text` et `info_lines` côté serveur
// --------------------------------------------------------------------------- //
export function fillText(text: string, fields: Record<string, string>): string {
  return text
    .split("\n")
    .filter((line) => {
      const keys = [...line.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).filter((k) => k in fields);
      return !keys.length || keys.some((key) => fields[key]);
    })
    .map((line) => line.replace(/\{(\w+)\}/g, (all, key: string) => fields[key] ?? all))
    .join("\n");
}

export function infoLines(
  block: Block,
  fields: Record<string, string>,
  known: DesignField[],
): string[] {
  const lines = block.fields
    .filter((key) => fields[key])
    .map((key) => {
      const prefix = block.prefixes ? (known.find((f) => f.key === key)?.prefix ?? "") : "";
      return prefix + fields[key];
    });
  return block.inline && lines.length ? [lines.join(" | ")] : lines;
}
