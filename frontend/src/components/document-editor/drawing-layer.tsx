/**
 * Dessin libre sur la page : sélection, points, plume et formes simples.
 *
 * La plume suit les usages des éditeurs d'images : clic pour un angle, clic et
 * glisser pour une courbe, Maj pour bloquer à 45°, Alt pour casser la courbe,
 * clic sur le premier point pour fermer, Entrée pour laisser ouvert.
 */
"use client";

import { useEffect, useRef, useState } from "react";

import { PAGE_HEIGHT, PAGE_WIDTH } from "@/lib/document-design";
import {
  ellipsePoints,
  groupBox,
  groupOf,
  insertPoint,
  lockAngle,
  lockSquare,
  point,
  rectPoints,
  resize,
  shapeBox,
  shapePath,
  toggleCorner,
  translate,
  type Box,
  type Point,
  type Shape,
  type XY,
} from "@/lib/drawing";

export type Tool = "select" | "points" | "pen" | "rect" | "ellipse" | "line" | "dash";

const VIEW = `0 0 ${PAGE_WIDTH} ${PAGE_HEIGHT}`;

function ShapeView({ shape }: { shape: Shape }) {
  if (shape.image) {
    const box = shapeBox(shape);
    return (
      <image
        href={shape.image}
        x={box.x}
        y={box.y}
        width={box.X - box.x}
        height={box.Y - box.y}
        preserveAspectRatio="none"
        opacity={shape.op / 100}
      />
    );
  }
  return (
    <path
      d={shapePath(shape)}
      fill={shape.fill || "none"}
      fillRule="evenodd"
      stroke={shape.stroke || "none"}
      strokeWidth={shape.w}
      strokeLinejoin="round"
      strokeDasharray={shape.dash ? `${shape.w * 4} ${shape.w * 3}` : undefined}
      opacity={shape.op / 100}
    />
  );
}

/** Formes d'un plan (derrière ou devant le texte), sans interaction. */
export function ShapesLayer({ shapes, front }: { shapes: Shape[]; front: boolean }) {
  const drawn = shapes.filter((shape) => shape.front === front);
  if (!drawn.length) return null;
  return (
    <svg
      aria-hidden="true"
      viewBox={VIEW}
      className="pointer-events-none absolute left-0 top-0 overflow-hidden"
      style={{ width: PAGE_WIDTH, height: PAGE_HEIGHT, zIndex: front ? 5 : undefined }}
    >
      {drawn.map((shape) => (
        <ShapeView key={shape.id} shape={shape} />
      ))}
    </svg>
  );
}

type Handle = { kind: "anchor" | "in" | "out"; index: number };

type Gesture =
  | { kind: "pen"; index: number; closing: boolean }
  | { kind: "move"; origin: XY; items: Shape[] }
  | { kind: "draw"; origin: XY; shape: Shape }
  | { kind: "corner"; corner: number; items: Shape[]; box: Box }
  | { kind: "handle"; handle: Handle; origin: XY; pts: Point[]; id: string };

interface Props {
  shapes: Shape[];
  /** Les étapes d'un même `gesture` s'annulent en une fois. */
  onChange: (change: (shapes: Shape[]) => Shape[], gesture?: string) => void;
  tool: Tool;
  onTool: (tool: Tool) => void;
  selected: string | null;
  onSelect: (id: string | null) => void;
  activePoint: number | null;
  onActivePoint: (index: number | null) => void;
  snap: boolean;
  /** Nouvelle forme avec le style courant. */
  create: (pts: Point[], closed: boolean) => Shape;
}

const MIN_SIZE = 4;
const CLOSE_REACH = 11;

export function DrawingLayer({
  shapes,
  onChange,
  tool,
  onTool,
  selected,
  onSelect,
  activePoint,
  onActivePoint,
  snap,
  create,
}: Props) {
  const svg = useRef<SVGSVGElement>(null);
  const gesture = useRef<Gesture | null>(null);
  const gestureKey = useRef("");
  // Tracé à la plume, hors du modèle tant qu'il n'est pas terminé.
  const [pen, setPenState] = useState<Point[] | null>(null);
  const penRef = useRef<Point[] | null>(null);
  const [hover, setHover] = useState<XY | null>(null);
  // Forme tirée à la souris, hors du modèle tant que le bouton est tenu.
  const [draft, setDraft] = useState<Shape | null>(null);

  const setPen = (next: Point[] | null) => {
    penRef.current = next;
    setPenState(next);
  };
  const shape = shapes.find((item) => item.id === selected) ?? null;
  const members = shape ? groupOf(shapes, shape) : [];
  const editing = tool === "select" || tool === "points";

  const position = (event: React.PointerEvent | React.MouseEvent, free = false): XY => {
    const rect = svg.current!.getBoundingClientRect();
    const x = ((event.clientX - rect.left) * PAGE_WIDTH) / rect.width;
    const y = ((event.clientY - rect.top) * PAGE_HEIGHT) / rect.height;
    return snap && !free ? { x: Math.round(x / 10) * 10, y: Math.round(y / 10) * 10 } : { x, y };
  };

  const setPoints = (id: string, pts: Point[]) =>
    onChange(
      (list) => list.map((item) => (item.id === id ? { ...item, pts } : item)),
      gestureKey.current,
    );

  /** Même transformation pour toute une importation. */
  const setAll = (items: Shape[], change: (pts: Point[]) => Point[]) => {
    const moved = new Map(items.map((item) => [item.id, change(item.pts)]));
    onChange(
      (list) => list.map((item) => ({ ...item, pts: moved.get(item.id) ?? item.pts })),
      gestureKey.current,
    );
  };

  const finishPen = (closed: boolean) => {
    const pts = penRef.current;
    setPen(null);
    setHover(null);
    gesture.current = null;
    if (!pts || pts.length < 2) return;
    const made = create(pts, closed);
    onChange((list) => [...list, made]);
    onSelect(made.id);
    onActivePoint(null);
  };

  // Le clavier et le changement d'outil passent par la dernière version connue.
  const finish = useRef(finishPen);
  useEffect(() => {
    finish.current = finishPen;
  });

  useEffect(() => {
    if (tool !== "pen") finish.current(false);
  }, [tool]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (!penRef.current) return;
      const undo = (event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "z";
      if (event.key === "Enter" || event.key === "Escape") {
        finish.current(false);
      } else if (undo || event.key === "Backspace" || event.key === "Delete") {
        const rest = penRef.current.slice(0, -1);
        setPen(rest.length ? rest : null);
      } else {
        return;
      }
      // Avant les raccourcis de la page, qui agiraient sur le modèle.
      event.preventDefault();
      event.stopPropagation();
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, []);

  const begin = (event: React.PointerEvent) => {
    event.preventDefault();
    svg.current?.setPointerCapture(event.pointerId);
    gestureKey.current = `draw-${event.timeStamp}`;
  };

  const onPointerDown = (event: React.PointerEvent) => {
    if (event.button) return;
    begin(event);
    if (tool === "pen") {
      const raw = position(event, true);
      const current = penRef.current ?? [];
      const first = current[0];
      if (current.length > 1 && Math.hypot(raw.x - first.x, raw.y - first.y) < CLOSE_REACH) {
        gesture.current = { kind: "pen", index: 0, closing: true };
        return;
      }
      let p = position(event);
      if (event.shiftKey && current.length) p = lockAngle(p, current[current.length - 1]);
      setPen([...current, point(p.x, p.y)]);
      gesture.current = { kind: "pen", index: current.length, closing: false };
      return;
    }
    if (editing) {
      onSelect(null);
      onActivePoint(null);
      return;
    }
    const origin = position(event);
    const line = tool === "line" || tool === "dash";
    const made = { ...create([point(origin.x, origin.y), point(origin.x, origin.y)], !line) };
    if (tool === "dash") made.dash = true;
    gesture.current = { kind: "draw", origin, shape: made };
  };

  const onShapeDown = (event: React.PointerEvent, item: Shape) => {
    if (event.button || !editing) return;
    event.stopPropagation();
    begin(event);
    if (tool === "points" && selected === item.id && !item.image) {
      const added = insertPoint(item, position(event, true));
      if (added) {
        onChange((list) => list.map((s) => (s.id === item.id ? { ...s, pts: added.pts } : s)));
        onActivePoint(added.index);
      }
      return;
    }
    onSelect(item.id);
    onActivePoint(null);
    if (tool === "select") {
      gesture.current = { kind: "move", origin: position(event), items: groupOf(shapes, item) };
    }
  };

  const onHandleDown = (event: React.PointerEvent, handle: Handle) => {
    if (event.button || !shape) return;
    event.stopPropagation();
    begin(event);
    onActivePoint(handle.index);
    if (handle.kind === "anchor" && event.altKey) {
      setPoints(shape.id, toggleCorner(shape, handle.index));
      return;
    }
    gesture.current = {
      kind: "handle",
      handle,
      origin: position(event),
      pts: shape.pts,
      id: shape.id,
    };
  };

  const onCornerDown = (event: React.PointerEvent, corner: number) => {
    if (event.button || !shape) return;
    event.stopPropagation();
    begin(event);
    gesture.current = { kind: "corner", corner, items: members, box: groupBox(members) };
  };

  const onPointerMove = (event: React.PointerEvent) => {
    const g = gesture.current;
    const current = penRef.current;
    if (!g) {
      if (!current) return;
      const p = position(event);
      setHover(event.shiftKey ? lockAngle(p, current[current.length - 1]) : p);
      return;
    }
    if (g.kind === "pen") {
      if (!current) return;
      const anchor = current[g.index];
      let p = position(event, true);
      if (event.shiftKey) p = lockAngle(p, anchor);
      const opposite = { x: 2 * anchor.x - p.x, y: 2 * anchor.y - p.y };
      const next = { ...anchor };
      if (g.closing) {
        Object.assign(next, { ix: opposite.x, iy: opposite.y });
        if (!event.altKey) Object.assign(next, { ox: p.x, oy: p.y });
      } else {
        Object.assign(next, { ox: p.x, oy: p.y });
        if (event.altKey) next.b = true;
        else Object.assign(next, { ix: opposite.x, iy: opposite.y });
      }
      setPen(current.map((item, i) => (i === g.index ? next : item)));
    } else if (g.kind === "draw") {
      let p = position(event);
      if (!g.shape.closed) {
        if (event.shiftKey) p = lockAngle(p, g.origin);
        setDraft({ ...g.shape, pts: [point(g.origin.x, g.origin.y), point(p.x, p.y)] });
        return;
      }
      if (event.shiftKey) p = lockSquare(p, g.origin);
      const pts = tool === "ellipse" ? ellipsePoints(g.origin, p) : rectPoints(g.origin, p);
      setDraft({ ...g.shape, pts });
    } else if (g.kind === "move") {
      const p = position(event);
      setAll(g.items, (pts) => translate(pts, p.x - g.origin.x, p.y - g.origin.y));
    } else if (g.kind === "corner") {
      const to = position(event);
      setAll(g.items, (pts) => resize(pts, g.box, g.corner, to, event.shiftKey));
    } else {
      const { kind, index } = g.handle;
      const anchor = g.pts[index];
      if (kind === "anchor") {
        const p = position(event);
        const [moved] = translate([anchor], p.x - g.origin.x, p.y - g.origin.y);
        setPoints(g.id, g.pts.map((item, i) => (i === index ? moved : item)));
        return;
      }
      let p = position(event, true);
      if (event.shiftKey) p = lockAngle(p, anchor);
      const free = anchor.b || event.altKey;
      const opposite = { x: 2 * anchor.x - p.x, y: 2 * anchor.y - p.y };
      const next = { ...anchor, b: free };
      if (kind === "out") {
        Object.assign(next, { ox: p.x, oy: p.y });
        if (!free) Object.assign(next, { ix: opposite.x, iy: opposite.y });
      } else {
        Object.assign(next, { ix: p.x, iy: p.y });
        if (!free) Object.assign(next, { ox: opposite.x, oy: opposite.y });
      }
      setPoints(g.id, g.pts.map((item, i) => (i === index ? next : item)));
    }
  };

  const onPointerUp = () => {
    const g = gesture.current;
    gesture.current = null;
    if (g?.kind === "pen" && g.closing) finishPen(true);
    if (g?.kind === "draw") {
      const box = draft && shapeBox(draft);
      setDraft(null);
      if (!draft || !box || Math.max(box.X - box.x, box.Y - box.y) < MIN_SIZE) return;
      onChange((list) => [...list, draft]);
      onSelect(draft.id);
      onTool("select");
    }
  };

  const last = pen?.[pen.length - 1];
  const box = members.length && editing ? groupBox(members) : null;
  const penShape = pen && { pts: pen, closed: false };

  return (
    <svg
      ref={svg}
      role="application"
      aria-label="Zone de dessin"
      viewBox={VIEW}
      className="absolute left-0 top-0 z-30 touch-none select-none text-primary"
      style={{
        width: PAGE_WIDTH,
        height: PAGE_HEIGHT,
        overflow: "visible",
        cursor: editing ? "default" : "crosshair",
      }}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={onPointerUp}
      onPointerCancel={onPointerUp}
      onDoubleClick={() => {
        // Le second clic a déjà posé un point de trop.
        if (!penRef.current) return;
        if (penRef.current.length > 2) setPen(penRef.current.slice(0, -1));
        finishPen(false);
      }}
      onClick={(event) => event.stopPropagation()}
    >
      <rect width={PAGE_WIDTH} height={PAGE_HEIGHT} fill="transparent" />
      {editing &&
        shapes.map((item) => (
          <path
            key={item.id}
            d={shapePath(item)}
            fill="transparent"
            stroke="transparent"
            strokeWidth={16}
            pointerEvents={item.fill || item.image ? "all" : "stroke"}
            style={{ cursor: tool === "select" ? "move" : "pointer" }}
            onPointerDown={(event) => onShapeDown(event, item)}
          />
        ))}
      {draft && <ShapeView shape={draft} />}

      {shape && box && (
        <>
          <path
            d={shapePath(shape)}
            fill="none"
            stroke="currentColor"
            strokeWidth={1.5}
            pointerEvents="none"
          />
          {tool === "points" && !shape.image ? (
            <PointHandles pts={shape.pts} active={activePoint} onDown={onHandleDown} />
          ) : (
            <>
              <rect
                x={box.x}
                y={box.y}
                width={box.X - box.x}
                height={box.Y - box.y}
                fill="none"
                stroke="currentColor"
                strokeDasharray="5 4"
                pointerEvents="none"
              />
              {[
                [box.x, box.y],
                [box.X, box.y],
                [box.X, box.Y],
                [box.x, box.Y],
              ].map(([x, y], corner) => (
                <rect
                  key={corner}
                  x={x - 6}
                  y={y - 6}
                  width={12}
                  height={12}
                  fill="white"
                  stroke="currentColor"
                  strokeWidth={2}
                  style={{ cursor: corner % 2 ? "nesw-resize" : "nwse-resize" }}
                  onPointerDown={(event) => onCornerDown(event, corner)}
                />
              ))}
            </>
          )}
        </>
      )}

      {pen && penShape && last && (
        <g pointerEvents="none">
          <path d={shapePath(penShape)} fill="none" stroke="currentColor" strokeWidth={1.5} />
          {hover && !gesture.current && (
            <path
              d={shapePath({ pts: [last, point(hover.x, hover.y)], closed: false })}
              fill="none"
              stroke="currentColor"
              strokeDasharray="5 4"
            />
          )}
          <PointHandles pts={pen} active={pen.length - 1} only={pen.length - 1} />
          {pen.length > 1 && (
            <circle cx={pen[0].x} cy={pen[0].y} r={10} fill="none" stroke="currentColor" />
          )}
        </g>
      )}
    </svg>
  );
}

function PointHandles({
  pts,
  active,
  only,
  onDown,
}: {
  pts: Point[];
  active: number | null;
  /** N'affiche les poignées que de ce point (plume). */
  only?: number;
  onDown?: (event: React.PointerEvent, handle: Handle) => void;
}) {
  return (
    <>
      {pts.map((p, index) => {
        if (only !== undefined && only !== index) return null;
        const ends = [
          { kind: "in" as const, x: p.ix, y: p.iy },
          { kind: "out" as const, x: p.ox, y: p.oy },
        ].filter((end) => end.x !== p.x || end.y !== p.y);
        return ends.map((end) => (
          <g key={`${index}-${end.kind}`}>
            <line x1={p.x} y1={p.y} x2={end.x} y2={end.y} stroke="currentColor" pointerEvents="none" />
            <circle
              cx={end.x}
              cy={end.y}
              r={5.5}
              fill="currentColor"
              stroke="white"
              strokeWidth={1.5}
              style={{ cursor: "grab" }}
              onPointerDown={(event) => onDown?.(event, { kind: end.kind, index })}
            />
          </g>
        ));
      })}
      {pts.map((p, index) => (
        <rect
          key={index}
          x={p.x - 5.5}
          y={p.y - 5.5}
          width={11}
          height={11}
          fill={active === index ? "currentColor" : "white"}
          stroke="currentColor"
          strokeWidth={2}
          style={{ cursor: "grab" }}
          onPointerDown={(event) => onDown?.(event, { kind: "anchor", index })}
        />
      ))}
    </>
  );
}
