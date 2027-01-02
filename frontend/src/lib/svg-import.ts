/**
 * Import d'un fichier SVG sous forme de tracés modifiables.
 *
 * Seule la géométrie est lue : ni script, ni style externe, ni lien du fichier
 * n'entre dans la page. Textes, dégradés et images du SVG sont ignorés.
 */
import {
  ellipsePoints,
  mapPoints,
  point,
  rectPoints,
  shapeBox,
  type Point,
  type Shape,
  type XY,
} from "@/lib/drawing";

/** Arc elliptique SVG découpé en courbes (annexe F.6 de la norme SVG). */
function arcCurves(
  from: XY,
  radiusX: number,
  radiusY: number,
  rotation: number,
  large: boolean,
  sweep: boolean,
  to: XY,
): [XY, XY, XY][] {
  let rx = Math.abs(radiusX);
  let ry = Math.abs(radiusY);
  if (!rx || !ry) return [[from, to, to]];
  if (from.x === to.x && from.y === to.y) return [];
  const phi = (rotation * Math.PI) / 180;
  const cos = Math.cos(phi);
  const sin = Math.sin(phi);
  const dx = (from.x - to.x) / 2;
  const dy = (from.y - to.y) / 2;
  const px = cos * dx + sin * dy;
  const py = -sin * dx + cos * dy;
  const grow = (px / rx) ** 2 + (py / ry) ** 2;
  if (grow > 1) {
    rx *= Math.sqrt(grow);
    ry *= Math.sqrt(grow);
  }
  const low = (rx * py) ** 2 + (ry * px) ** 2;
  const factor =
    (large === sweep ? -1 : 1) * Math.sqrt(Math.max(0, ((rx * ry) ** 2 - low) / low));
  const ccx = (factor * rx * py) / ry;
  const ccy = (-factor * ry * px) / rx;
  const cx = cos * ccx - sin * ccy + (from.x + to.x) / 2;
  const cy = sin * ccx + cos * ccy + (from.y + to.y) / 2;
  const start = Math.atan2((py - ccy) / ry, (px - ccx) / rx);
  let turn = Math.atan2((-py - ccy) / ry, (-px - ccx) / rx) - start;
  if (sweep && turn < 0) turn += 2 * Math.PI;
  if (!sweep && turn > 0) turn -= 2 * Math.PI;
  const count = Math.max(1, Math.ceil(Math.abs(turn) / (Math.PI / 2) - 1e-9));
  const step = turn / count;
  const handle = (4 / 3) * Math.tan(step / 4);
  const place = (x: number, y: number): XY => ({
    x: cx + cos * rx * x - sin * ry * y,
    y: cy + sin * rx * x + cos * ry * y,
  });
  return Array.from({ length: count }, (_, i): [XY, XY, XY] => {
    const a = start + i * step;
    const b = a + step;
    return [
      place(Math.cos(a) - handle * Math.sin(a), Math.sin(a) + handle * Math.cos(a)),
      place(Math.cos(b) + handle * Math.sin(b), Math.sin(b) - handle * Math.cos(b)),
      i === count - 1 ? to : place(Math.cos(b), Math.sin(b)),
    ];
  });
}

const ARGUMENTS: Record<string, number> = { M: 2, L: 2, H: 1, V: 1, C: 6, S: 4, Q: 4, T: 2, A: 7, Z: 0 };

/** Découpe `d` en commandes ; les drapeaux d'arc peuvent être collés (`a1 1 0 01…`). */
function* commands(d: string): Generator<[string, number[]]> {
  for (const [, letter, rest] of d.matchAll(/([MLHVCSQTAZ])([^MLHVCSQTAZ]*)/gi)) {
    const size = ARGUMENTS[letter.toUpperCase()];
    if (!size) {
      yield [letter, []];
      continue;
    }
    const values: number[] = [];
    let text = rest;
    for (;;) {
      const flag = size === 7 && [3, 4].includes(values.length % 7);
      const match = (flag ? /^[\s,]*([01])/ : /^[\s,]*([-+]?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?)/i).exec(
        text,
      );
      if (!match) break;
      values.push(Number(match[1]));
      text = text.slice(match[0].length);
    }
    for (let i = 0; i + size <= values.length; i += size) {
      // Après un déplacement, les couples suivants sont des droites.
      const name = letter === "M" && i ? "L" : letter === "m" && i ? "l" : letter;
      yield [name, values.slice(i, i + size)];
    }
  }
}

/** Points d'un attribut `d` ; chaque contour commence par un point `m`. */
export function parsePath(d: string): { pts: Point[]; closed: boolean } {
  const pts: Point[] = [];
  let first = 0;
  let pen: XY = { x: 0, y: 0 };
  let control: XY | null = null;
  let previous = "";
  let closed = false;
  let fresh = true;

  const open = () => {
    if (!fresh) return;
    first = pts.length;
    pts.push({ ...point(pen.x, pen.y), m: pts.length > 0 });
    fresh = false;
  };
  const curve = (a: XY, b: XY, to: XY) => {
    open();
    Object.assign(pts[pts.length - 1], { ox: a.x, oy: a.y });
    pts.push(point(to.x, to.y, b.x, b.y));
    pen = to;
  };

  for (const [letter, v] of commands(d)) {
    const name = letter.toUpperCase();
    const from = pen;
    const relative = letter !== name;
    const at = (i: number): XY =>
      relative ? { x: from.x + v[i], y: from.y + v[i + 1] } : { x: v[i], y: v[i + 1] };
    const mirrored = (kinds: string): XY =>
      control && kinds.includes(previous)
        ? { x: 2 * from.x - control.x, y: 2 * from.y - control.y }
        : from;
    let next: XY | null = null;

    if (name === "M") {
      pen = at(0);
      fresh = true;
    } else if (name === "L") {
      curve(from, at(0), at(0));
    } else if (name === "H") {
      const to = { x: relative ? from.x + v[0] : v[0], y: from.y };
      curve(from, to, to);
    } else if (name === "V") {
      const to = { x: from.x, y: relative ? from.y + v[0] : v[0] };
      curve(from, to, to);
    } else if (name === "C" || name === "S") {
      const a = name === "C" ? at(0) : mirrored("CS");
      next = at(name === "C" ? 2 : 0);
      curve(a, next, at(name === "C" ? 4 : 2));
    } else if (name === "Q" || name === "T") {
      next = name === "Q" ? at(0) : mirrored("QT");
      const to = at(name === "Q" ? 2 : 0);
      const third = (end: XY, c: XY): XY => ({
        x: end.x + (2 / 3) * (c.x - end.x),
        y: end.y + (2 / 3) * (c.y - end.y),
      });
      curve(third(from, next), third(to, next), to);
    } else if (name === "A") {
      for (const [a, b, to] of arcCurves(from, v[0], v[1], v[2], !!v[3], !!v[4], at(5))) {
        curve(a, b, to);
      }
    } else if (name === "Z" && !fresh) {
      closed = true;
      const start = pts[first];
      const last = pts[pts.length - 1];
      // Le dernier point revient sur le premier : un seul suffit.
      if (pts.length - 1 > first && Math.hypot(last.x - start.x, last.y - start.y) < 1e-3) {
        Object.assign(start, { ix: last.ix, iy: last.iy });
        pts.pop();
      }
      pen = { x: start.x, y: start.y };
      fresh = true;
    }
    control = next;
    previous = name;
  }
  return { pts, closed };
}

const NAMED: Record<string, string> = { black: "#000000", white: "#ffffff", red: "#ff0000" };

/** Couleur SVG vers `#rrggbb` ; vide pour `none`, `null` si non reconnue. */
export function parseColor(raw: string | null): string | null {
  const value = (raw ?? "").trim().toLowerCase();
  if (!value) return null;
  if (value === "none" || value === "transparent") return "";
  if (/^#[0-9a-f]{6}$/.test(value)) return value;
  if (/^#[0-9a-f]{3}$/.test(value)) return `#${[...value.slice(1)].map((c) => c + c).join("")}`;
  const rgb = /^rgb\(\s*(\d+)[\s,]+(\d+)[\s,]+(\d+)\s*\)$/.exec(value);
  if (rgb) {
    const hex = (part: string) => Math.min(255, Number(part)).toString(16).padStart(2, "0");
    return `#${rgb.slice(1).map(hex).join("")}`;
  }
  return NAMED[value] ?? null;
}

/** Attribut de présentation, hérité des parents et prioritaire dans `style`. */
function inherited(element: Element, name: string): string | null {
  for (let node: Element | null = element; node; node = node.parentElement) {
    const style = new RegExp(`(?:^|;)\\s*${name}\\s*:\\s*([^;]+)`, "i").exec(
      node.getAttribute("style") ?? "",
    );
    const value = style?.[1] ?? node.getAttribute(name);
    if (value && value !== "inherit") return value;
  }
  return null;
}

function outline(element: Element): { pts: Point[]; closed: boolean } | null {
  const n = (name: string) => parseFloat(element.getAttribute(name) ?? "") || 0;
  switch (element.tagName.toLowerCase()) {
    case "path":
      return parsePath(element.getAttribute("d") ?? "");
    case "rect":
      return {
        pts: rectPoints({ x: n("x"), y: n("y") }, { x: n("x") + n("width"), y: n("y") + n("height") }),
        closed: true,
      };
    case "circle":
    case "ellipse": {
      const rx = n("rx") || n("r");
      const ry = n("ry") || n("r");
      return {
        pts: ellipsePoints({ x: n("cx") - rx, y: n("cy") - ry }, { x: n("cx") + rx, y: n("cy") + ry }),
        closed: true,
      };
    }
    case "line":
      return { pts: [point(n("x1"), n("y1")), point(n("x2"), n("y2"))], closed: false };
    case "polygon":
    case "polyline": {
      const values = (element.getAttribute("points") ?? "").match(/[-+]?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?/gi);
      const numbers = (values ?? []).map(Number);
      const pts: Point[] = [];
      for (let i = 0; i + 1 < numbers.length; i += 2) pts.push(point(numbers[i], numbers[i + 1]));
      return { pts, closed: element.tagName.toLowerCase() === "polygon" };
    }
    default:
      return null;
  }
}

export type ImportedShape = Pick<Shape, "pts" | "closed" | "fill" | "stroke" | "w" | "op">;

const MAX_SHAPES = 300;
const MAX_POINTS = 3000;

/** Tracés d'un SVG, ramenés à `size` points de large ou de haut, dans la page. */
export function importSvg(source: string, size = 300): ImportedShape[] {
  const doc = new DOMParser().parseFromString(source, "image/svg+xml");
  if (doc.querySelector("parsererror") || doc.documentElement.tagName.toLowerCase() !== "svg") {
    return [];
  }
  const found: ImportedShape[] = [];
  for (const element of doc.querySelectorAll("path,rect,circle,ellipse,line,polygon,polyline")) {
    if (element.closest("defs,clipPath,mask,pattern,symbol,marker")) continue;
    const drawn = outline(element);
    if (!drawn || drawn.pts.length < 2 || drawn.pts.length > MAX_POINTS) continue;

    let { pts } = drawn;
    let scale = 1;
    for (let node: Element | null = element; node; node = node.parentElement) {
      const matrix = (node as SVGGraphicsElement).transform?.baseVal?.consolidate()?.matrix;
      if (!matrix) continue;
      pts = mapPoints(pts, (p) => ({
        x: matrix.a * p.x + matrix.c * p.y + matrix.e,
        y: matrix.b * p.x + matrix.d * p.y + matrix.f,
      }));
      scale *= Math.sqrt(Math.abs(matrix.a * matrix.d - matrix.b * matrix.c));
    }
    const stroke = parseColor(inherited(element, "stroke")) ?? "";
    // Sans indication, le SVG remplit en noir ; un dégradé devient du noir aussi.
    const fill = parseColor(inherited(element, "fill")) ?? "#000000";
    if (!fill && !stroke) continue;
    const opacity = parseFloat(inherited(element, "opacity") ?? "1");
    found.push({
      pts,
      closed: drawn.closed,
      fill: element.tagName.toLowerCase() === "line" ? "" : fill,
      stroke,
      w: (parseFloat(inherited(element, "stroke-width") ?? "1") || 1) * scale,
      op: Math.round(Math.min(1, Math.max(0, Number.isNaN(opacity) ? 1 : opacity)) * 100),
    });
    if (found.length === MAX_SHAPES) break;
  }
  if (!found.length) return [];

  const boxes = found.map(shapeBox);
  const left = Math.min(...boxes.map((b) => b.x));
  const top = Math.min(...boxes.map((b) => b.y));
  const width = Math.max(...boxes.map((b) => b.X)) - left;
  const height = Math.max(...boxes.map((b) => b.Y)) - top;
  const ratio = size / Math.max(width, height, 1);
  return found.map((shape) => ({
    ...shape,
    w: Math.min(60, Math.max(0.5, shape.w * ratio)),
    pts: mapPoints(shape.pts, (p) => ({ x: 60 + (p.x - left) * ratio, y: 60 + (p.y - top) * ratio })),
  }));
}
