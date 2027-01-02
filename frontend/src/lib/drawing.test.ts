import { historyReducer, type HistoryState } from "@/hooks/useDesignHistory";
import type { Design } from "@/lib/document-design";
import {
  ellipsePoints,
  insertPoint,
  lockAngle,
  point,
  rectPoints,
  removePoint,
  resize,
  segments,
  shapeBox,
  shapePath,
  toggleCorner,
  type Shape,
} from "@/lib/drawing";
import { parseColor, parsePath } from "@/lib/svg-import";

const shape = (pts: Shape["pts"], closed = true): Shape => ({
  id: "s", pts, closed, fill: "#112233", stroke: "", w: 2, dash: false, op: 100,
  front: false, pages: "first", image: "", group: "",
});
const box = (made: Pick<Shape, "pts" | "closed">) => {
  const { x, y, X, Y } = shapeBox(made);
  return [x, y, X, Y].map((v) => Math.round(v * 10) / 10);
};

describe("formes", () => {
  it("mesure un rectangle et une ellipse", () => {
    expect(box(shape(rectPoints({ x: 10, y: 20 }, { x: 110, y: 70 })))).toEqual([10, 20, 110, 70]);
    expect(box(shape(ellipsePoints({ x: 0, y: 0 }, { x: 100, y: 50 })))).toEqual([0, 0, 100, 50]);
  });

  it("ajoute un point sans déformer la courbe", () => {
    const ellipse = shape(ellipsePoints({ x: 0, y: 0 }, { x: 100, y: 100 }));
    const added = insertPoint(ellipse, { x: 85, y: 15 })!;
    expect(added.pts).toHaveLength(5);
    expect(box(shape(added.pts))).toEqual([0, 0, 100, 100]);
    expect(Math.hypot(added.pts[added.index].x - 50, added.pts[added.index].y - 50)).toBeCloseTo(50, 0);
    expect(insertPoint(ellipse, { x: 50, y: 50 })).toBeNull();
  });

  it("retire un point, mais garde au moins deux points", () => {
    const square = shape(rectPoints({ x: 0, y: 0 }, { x: 10, y: 10 }));
    expect(removePoint(square, 1)).toHaveLength(3);
    expect(removePoint(shape([point(0, 0), point(1, 1)], false), 0)).toBeNull();
  });

  it("étire depuis le coin opposé", () => {
    const pts = rectPoints({ x: 0, y: 0 }, { x: 10, y: 20 });
    const area = shapeBox(shape(pts));
    expect(box(shape(resize(pts, area, 2, { x: 30, y: 20 }, false)))).toEqual([0, 0, 30, 20]);
    expect(box(shape(resize(pts, area, 2, { x: 30, y: 20 }, true)))).toEqual([0, 0, 30, 60]);
    expect(box(shape(resize(pts, area, 0, { x: 5, y: 10 }, false)))).toEqual([5, 10, 10, 20]);
  });

  it("passe d'un angle à une courbe et revient", () => {
    const square = shape(rectPoints({ x: 0, y: 0 }, { x: 10, y: 10 }));
    const curved = shape(toggleCorner(square, 0));
    expect(curved.pts[0].ox).not.toBe(0);
    expect(toggleCorner(curved, 0)).toEqual(square.pts);
  });

  it("bloque l'angle à 45°", () => {
    const at = lockAngle({ x: 10, y: 1 }, { x: 0, y: 0 });
    expect(at.y).toBeCloseTo(0);
  });
});

describe("import SVG", () => {
  it("lit les commandes absolues, relatives et répétées", () => {
    expect(box(parsePath("M10 10h20v30H10z"))).toEqual([10, 10, 30, 40]);
    expect(box(parsePath("m10,10 20,0 0,30-20,0z"))).toEqual([10, 10, 30, 40]);
    expect(parsePath("M0 0L10 0 10 10").pts).toHaveLength(3);
  });

  it("sépare les contours, trous compris", () => {
    const ring = parsePath("M0 0h10v10h-10zm2 2h6v6h-6z");
    expect(ring.closed).toBe(true);
    expect(ring.pts.filter((p) => p.m)).toHaveLength(1);
    expect(shapePath(ring).match(/M/g)).toHaveLength(2);
    expect(segments(ring)).toHaveLength(8);
    expect(box(ring)).toEqual([0, 0, 10, 10]);
  });

  it("convertit un arc, même aux drapeaux collés", () => {
    expect(box(parsePath("M0 50A50 50 0 1 1 100 50A50 50 0 1 1 0 50z"))).toEqual([0, 0, 100, 100]);
    expect(box(parsePath("M0 50a50 50 0 01100 0"))).toEqual([0, 0, 100, 50]);
  });

  it("convertit les courbes quadratiques et lissées", () => {
    expect(box(parsePath("M0 0Q50 100 100 0"))).toEqual([0, 0, 100, 50]);
    expect(box(parsePath("M0 0Q25 50 50 0T100 0"))).toEqual([0, -25, 100, 25]);
  });

  it("lit les couleurs", () => {
    expect(["none", "#ABC", "rgb(255, 0, 16)", "url(#a)", null].map(parseColor)).toEqual(
      ["", "#aabbcc", "#ff0010", null, null],
    );
  });
});

it("l'historique réunit les étapes d'un même geste", () => {
  const start = { version: 1 } as Design;
  let state: HistoryState = { past: [], present: start, future: [], gesture: null };
  const change = (gesture?: string) => {
    state = historyReducer(state, { type: "change", change: (d) => ({ ...d }), gesture });
  };
  change("g");
  change("g");
  change("h");
  expect(state.past).toHaveLength(2);
  state = historyReducer(historyReducer(state, { type: "undo" }), { type: "undo" });
  expect(state.present).toBe(start);
  state = historyReducer(state, { type: "redo" });
  expect(state.future).toHaveLength(1);
  expect(historyReducer(state, { type: "change", change: (d) => d })).toBe(state);
});
