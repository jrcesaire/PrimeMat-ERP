/**
 * Formes libres de l'éditeur de modèles : géométrie des tracés (courbes de
 * Bézier cubiques), sans rendu. Coordonnées en points de page (794 × 1123).
 */
export interface Point {
  x: number;
  y: number;
  /** Poignée d'arrivée. */
  ix: number;
  iy: number;
  /** Poignée de départ. */
  ox: number;
  oy: number;
  /** Poignées indépendantes l'une de l'autre. */
  b: boolean;
  /** Ouvre un nouveau contour (trous, lettres importées). */
  m: boolean;
}

export interface Shape {
  id: string;
  pts: Point[];
  closed: boolean;
  fill: string;
  stroke: string;
  w: number;
  dash: boolean;
  op: number;
  front: boolean;
  pages: "first" | "all";
  image: string;
  /** Formes importées ensemble : elles se déplacent d'un bloc. */
  group: string;
}

export interface XY {
  x: number;
  y: number;
}

export interface Box {
  x: number;
  y: number;
  X: number;
  Y: number;
}

export function point(x: number, y: number, ix = x, iy = y, ox = x, oy = y): Point {
  return { x, y, ix, iy, ox, oy, b: false, m: false };
}

/** Cercle approché par quatre courbes : longueur des poignées pour un rayon de 1. */
const ROUND = 0.5523;

export const rectPoints = (a: XY, b: XY): Point[] => [
  point(a.x, a.y),
  point(b.x, a.y),
  point(b.x, b.y),
  point(a.x, b.y),
];

export function ellipsePoints(a: XY, b: XY): Point[] {
  const cx = (a.x + b.x) / 2;
  const cy = (a.y + b.y) / 2;
  const rx = (b.x - a.x) / 2;
  const ry = (b.y - a.y) / 2;
  const kx = rx * ROUND;
  const ky = ry * ROUND;
  return [
    point(cx, cy - ry, cx - kx, cy - ry, cx + kx, cy - ry),
    point(cx + rx, cy, cx + rx, cy - ky, cx + rx, cy + ky),
    point(cx, cy + ry, cx + kx, cy + ry, cx - kx, cy + ry),
    point(cx - rx, cy, cx - rx, cy + ky, cx - rx, cy - ky),
  ];
}

/** Dessins tout faits, à retoucher ensuite point par point. */
export const DRAWN_BLOCKS: { key: string; label: string; pts: Point[] }[] = [
  {
    key: "band-top",
    label: "Bandeau en haut",
    pts: rectPoints({ x: 0, y: 0 }, { x: 794, y: 150 }),
  },
  {
    key: "step-top",
    label: "Bandeau à décroché",
    pts: [
      point(0, 0),
      point(794, 0),
      point(794, 148),
      point(452, 148, 452, 148, 432, 148),
      point(412, 169, 424, 158, 400, 180),
      point(374, 188, 392, 188, 374, 188),
      point(0, 188),
    ],
  },
  {
    key: "wave",
    label: "Vague en bas",
    pts: [
      point(0, 1010, 0, 1010, 200, 940),
      point(420, 1030, 250, 1060, 560, 1005),
      point(794, 960, 680, 960, 794, 960),
      point(794, 1123),
      point(0, 1123),
    ],
  },
  {
    key: "corner",
    label: "Coin arrondi",
    pts: [
      point(794, 1123),
      point(594, 1123, 594, 1123, 690, 1100),
      point(794, 923, 780, 1020, 794, 923),
    ],
  },
  {
    key: "band-bottom",
    label: "Bandeau en bas",
    pts: rectPoints({ x: 0, y: 1093 }, { x: 794, y: 1123 }),
  },
];

/** Indices des points, contour par contour. */
function contours(shape: Pick<Shape, "pts">): number[][] {
  const out: number[][] = [];
  shape.pts.forEach((p, i) => {
    if (!out.length || p.m) out.push([]);
    out[out.length - 1].push(i);
  });
  return out;
}

/** Segments `[départ, arrivée]`, en indices de points. */
export function segments(shape: Pick<Shape, "pts" | "closed">): [number, number][] {
  return contours(shape).flatMap((ids) =>
    ids
      .slice(0, shape.closed ? undefined : -1)
      .map((id, i): [number, number] => [id, ids[(i + 1) % ids.length]]),
  );
}

const round = (value: number) => Math.round(value * 10) / 10;

export function shapePath(shape: Pick<Shape, "pts" | "closed">): string {
  const { pts } = shape;
  return contours(shape)
    .map((ids) => {
      const next = shape.closed ? [...ids.slice(1), ids[0]] : ids.slice(1);
      const start = `M${round(pts[ids[0]].x)} ${round(pts[ids[0]].y)}`;
      const curves = next.map((id, i) => {
        const a = pts[ids[i]];
        const b = pts[id];
        return `C${[a.ox, a.oy, b.ix, b.iy, b.x, b.y].map(round).join(" ")}`;
      });
      return start + curves.join("") + (shape.closed ? "Z" : "");
    })
    .join("");
}

/** Point de la courbe entre `a` et `b`, pour `t` de 0 à 1. */
export function pointAt(a: Point, b: Point, t: number): XY {
  const u = 1 - t;
  const mix = (p: number, q: number, r: number, s: number) =>
    u * u * u * p + 3 * u * u * t * q + 3 * u * t * t * r + t * t * t * s;
  return { x: mix(a.x, a.ox, b.ix, b.x), y: mix(a.y, a.oy, b.iy, b.y) };
}

export function shapeBox(shape: Pick<Shape, "pts" | "closed">): Box {
  let box: Box = { x: Infinity, y: Infinity, X: -Infinity, Y: -Infinity };
  const add = (p: XY) => {
    box = {
      x: Math.min(box.x, p.x),
      y: Math.min(box.y, p.y),
      X: Math.max(box.X, p.x),
      Y: Math.max(box.Y, p.y),
    };
  };
  shape.pts.forEach(add);
  for (const [a, b] of segments(shape)) {
    for (let i = 1; i < 16; i += 1) add(pointAt(shape.pts[a], shape.pts[b], i / 16));
  }
  return box;
}

/** La forme et celles importées avec elle. */
export const groupOf = (shapes: Shape[], shape: Shape): Shape[] =>
  shape.group ? shapes.filter((item) => item.group === shape.group) : [shape];

export function groupBox(shapes: Shape[]): Box {
  const boxes = shapes.map(shapeBox);
  return {
    x: Math.min(...boxes.map((box) => box.x)),
    y: Math.min(...boxes.map((box) => box.y)),
    X: Math.max(...boxes.map((box) => box.X)),
    Y: Math.max(...boxes.map((box) => box.Y)),
  };
}

/** Applique une même transformation aux points et à leurs poignées. */
export const mapPoints = (pts: Point[], change: (p: XY) => XY): Point[] =>
  pts.map((p) => {
    const at = change(p);
    const into = change({ x: p.ix, y: p.iy });
    const out = change({ x: p.ox, y: p.oy });
    return { ...p, x: at.x, y: at.y, ix: into.x, iy: into.y, ox: out.x, oy: out.y };
  });

export const translate = (pts: Point[], dx: number, dy: number): Point[] =>
  mapPoints(pts, (p) => ({ x: p.x + dx, y: p.y + dy }));

/** Étire depuis le coin opposé au coin `corner` (0 : haut gauche, sens horaire). */
export function resize(pts: Point[], box: Box, corner: number, to: XY, keepRatio: boolean): Point[] {
  const corners = [
    { x: box.x, y: box.y },
    { x: box.X, y: box.y },
    { x: box.X, y: box.Y },
    { x: box.x, y: box.Y },
  ];
  const fixed = corners[(corner + 2) % 4];
  const moved = corners[corner];
  let sx = moved.x === fixed.x ? 1 : (to.x - fixed.x) / (moved.x - fixed.x);
  let sy = moved.y === fixed.y ? 1 : (to.y - fixed.y) / (moved.y - fixed.y);
  if (keepRatio) sx = sy = Math.max(sx, sy);
  return mapPoints(pts, (p) => ({
    x: fixed.x + (p.x - fixed.x) * sx,
    y: fixed.y + (p.y - fixed.y) * sy,
  }));
}

/** Ramène la direction depuis `origin` au multiple de 45° le plus proche. */
export function lockAngle(p: XY, origin: XY): XY {
  const length = Math.hypot(p.x - origin.x, p.y - origin.y);
  const step = Math.PI / 4;
  const angle = Math.round(Math.atan2(p.y - origin.y, p.x - origin.x) / step) * step;
  return { x: origin.x + length * Math.cos(angle), y: origin.y + length * Math.sin(angle) };
}

/** Coin opposé d'un carré (ou cercle) tiré de `origin` vers `p`. */
export function lockSquare(p: XY, origin: XY): XY {
  const side = Math.max(Math.abs(p.x - origin.x), Math.abs(p.y - origin.y));
  return {
    x: origin.x + side * (p.x < origin.x ? -1 : 1),
    y: origin.y + side * (p.y < origin.y ? -1 : 1),
  };
}

/** Ajoute un point sur le contour, sans le déformer. `null` si trop loin. */
export function insertPoint(
  shape: Shape,
  p: XY,
  reach = 12,
): { pts: Point[]; index: number } | null {
  let best: { a: number; b: number; t: number; d: number } | null = null;
  for (const [a, b] of segments(shape)) {
    for (let i = 1; i < 40; i += 1) {
      const at = pointAt(shape.pts[a], shape.pts[b], i / 40);
      const d = Math.hypot(at.x - p.x, at.y - p.y);
      if (d < (best?.d ?? reach)) best = { a, b, t: i / 40, d };
    }
  }
  if (!best) return null;
  const pts = shape.pts.map((item) => ({ ...item }));
  const a = pts[best.a];
  const b = pts[best.b];
  const mix = (from: XY, to: XY): XY => ({
    x: from.x + (to.x - from.x) * best.t,
    y: from.y + (to.y - from.y) * best.t,
  });
  // Découpe de De Casteljau : les deux moitiés suivent la courbe d'origine.
  const a1 = mix(a, { x: a.ox, y: a.oy });
  const mid = mix({ x: a.ox, y: a.oy }, { x: b.ix, y: b.iy });
  const b1 = mix({ x: b.ix, y: b.iy }, b);
  const into = mix(a1, mid);
  const out = mix(mid, b1);
  const at = mix(into, out);
  Object.assign(a, { ox: a1.x, oy: a1.y });
  Object.assign(b, { ix: b1.x, iy: b1.y });
  pts.splice(best.a + 1, 0, point(at.x, at.y, into.x, into.y, out.x, out.y));
  return { pts, index: best.a + 1 };
}

/** Retire un point. `null` si son contour n'aurait plus de forme. */
export function removePoint(shape: Shape, index: number): Point[] | null {
  const contour = contours(shape).find((ids) => ids.includes(index));
  if (!contour || contour.length <= 2) return null;
  const pts = shape.pts.map((p) => ({ ...p }));
  if (contour[0] === index && pts[index].m) pts[contour[1]].m = true;
  pts.splice(index, 1);
  return pts;
}

/** Passe un point de l'angle à la courbe, et inversement. */
export function toggleCorner(shape: Shape, index: number): Point[] {
  const ids = contours(shape).find((list) => list.includes(index)) ?? [];
  const at = ids.indexOf(index);
  return shape.pts.map((p, i) => {
    if (i !== index) return p;
    const flat = p.ix === p.x && p.iy === p.y && p.ox === p.x && p.oy === p.y;
    if (!flat) return { ...p, ix: p.x, iy: p.y, ox: p.x, oy: p.y, b: false };
    const before = shape.pts[ids[(at - 1 + ids.length) % ids.length]];
    const after = shape.pts[ids[(at + 1) % ids.length]];
    const dx = (after.x - before.x) / 5;
    const dy = (after.y - before.y) / 5;
    return { ...p, ix: p.x - dx, iy: p.y - dy, ox: p.x + dx, oy: p.y + dy, b: false };
  });
}
