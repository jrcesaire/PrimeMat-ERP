/**
 * Page A4 de l'éditeur : rangées, colonnes et blocs, avec dépôt à la souris.
 *
 * La page garde ses mesures réelles (794 × 1123) ; `zoom` ne change que
 * l'affichage. Elle reste blanche dans les deux thèmes, comme à l'impression.
 */
"use client";

import { Fragment, useRef, useState } from "react";
import { GripHorizontal } from "lucide-react";

import { BlockView, hasFill, INK } from "@/components/document-editor/block-view";
import type { Watermark } from "@/hooks/useDocumentDesign";
import {
  blockLabel,
  PAGE_HEIGHT,
  PAGE_WIDTH,
  resizeColumns,
  ZONES,
  type Cell,
  type Design,
  type DesignField,
  type DesignValues,
  type Row,
  type Zone,
} from "@/lib/document-design";
import { cn } from "@/lib/utils";

/** Élément en cours de déplacement. */
export type Dragged =
  | { kind: "new"; key: string }
  | { kind: "block"; id: string }
  | { kind: "row"; id: string };

export interface Selection {
  row: string;
  cell: string;
  block: string | null;
}

interface Props {
  design: Design;
  values: DesignValues;
  known: DesignField[];
  watermark?: Watermark;
  zoom: number;
  selection: Selection | null;
  onSelect: (selection: Selection | null) => void;
  dragged: Dragged | null;
  onDrag: (dragged: Dragged | null) => void;
  /** Dépose l'élément déplacé dans une colonne. */
  onDropBlock: (cellId: string, index: number) => void;
  /** Dépose la rangée déplacée. */
  onDropRow: (zone: Zone, index: number) => void;
  onResize: (rowId: string, cells: Cell[], gesture: string) => void;
  /** Formes libres, derrière puis devant le texte. */
  back: React.ReactNode;
  front: React.ReactNode;
  /** Mode dessin : la mise en page ne réagit plus. */
  locked: boolean;
}

const ZONE_LABELS: Record<Zone, string> = {
  header: "En-tête",
  body: "Corps",
  footer: "Pied de page",
};

export function PageCanvas(props: Props) {
  const { design, zoom, watermark, locked } = props;
  const { page } = design;
  const [target, setTarget] = useState<string | null>(null);

  return (
    <div style={{ width: PAGE_WIDTH * zoom }} className="mx-auto">
      {/* `zoom` (et non `transform`) : la hauteur de la page suit son échelle. */}
      <div
        style={{
          zoom,
          width: PAGE_WIDTH,
          minHeight: PAGE_HEIGHT,
          background: "#ffffff",
          color: page.color || "#1d2433",
          fontSize: 12,
          lineHeight: 1.5,
          colorScheme: "light",
        }}
        className="relative isolate flex flex-col shadow-md"
        onClick={(event) => {
          if (event.target === event.currentTarget) props.onSelect(null);
        }}
      >
        {props.back}
        <div
          inert={locked}
          className="relative flex flex-1 flex-col"
          style={{ paddingTop: page.margin_top, paddingBottom: page.margin_bottom }}
        >
          {ZONES.map((zone) => (
            <ZoneView key={zone} {...props} zone={zone} target={target} setTarget={setTarget} />
          ))}
        </div>
        {/* Après les rangées : au-dessus de leurs fonds, sous leurs textes (`INK`). */}
        {watermark?.exists && watermark.preview && (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={watermark.preview}
            alt=""
            draggable={false}
            className="pointer-events-none absolute left-1/2 -translate-x-1/2 -translate-y-1/2 object-contain"
            style={{
              top: PAGE_HEIGHT / 2,
              width: PAGE_WIDTH * 0.55,
              maxHeight: PAGE_HEIGHT * 0.5,
              opacity: watermark.opacity / 100,
              filter: `saturate(${watermark.saturation}%)`,
            }}
          />
        )}
        {props.front}
      </div>
    </div>
  );
}

type Inner = Props & { target: string | null; setTarget: (target: string | null) => void };

function ZoneView({ zone, ...props }: Inner & { zone: Zone }) {
  const { design, dragged, target, setTarget, onDropRow, locked } = props;
  const rows = design[zone];

  return (
    <div
      role="group"
      aria-label={ZONE_LABELS[zone]}
      className={cn("relative", zone === "body" && "flex-1")}
      onDragOver={(event) => {
        if (!dragged) return;
        event.preventDefault();
        setTarget(`row:${zone}:${rows.length}`);
      }}
      onDragLeave={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setTarget(null);
      }}
      onDrop={(event) => {
        if (!dragged) return;
        event.preventDefault();
        setTarget(null);
        onDropRow(zone, rows.length);
      }}
      onClick={(event) => {
        if (event.target === event.currentTarget) props.onSelect(null);
      }}
    >
      {!locked && (
        <span
          aria-hidden="true"
          className="pointer-events-none absolute right-full top-0 mr-2 whitespace-nowrap rounded-control bg-surface px-1.5 text-tiny text-muted"
        >
          {ZONE_LABELS[zone]}
        </span>
      )}
      {rows.map((row, index) => (
        <Fragment key={row.id}>
          <RowDrop {...{ zone, index, dragged, target, setTarget, onDropRow }} />
          <RowView {...props} zone={zone} index={index} row={row} />
        </Fragment>
      ))}
      <RowDrop {...{ zone, index: rows.length, dragged, target, setTarget, onDropRow }} last />
    </div>
  );
}

/** Interstice entre deux rangées ; il ne s'ouvre que pendant un déplacement. */
function RowDrop({
  zone,
  index,
  dragged,
  target,
  setTarget,
  onDropRow,
  last = false,
}: Pick<Inner, "dragged" | "target" | "setTarget" | "onDropRow"> & {
  zone: Zone;
  index: number;
  last?: boolean;
}) {
  // Un élément neuf ou un bloc lâché ici crée sa propre rangée.
  if (!dragged) return null;
  const key = `row:${zone}:${index}`;
  return (
    <div className="relative z-20 h-0">
      <div
        className={cn(
          "absolute inset-x-0 flex items-center px-4",
          last ? "top-0 h-7" : "-top-2 h-4",
        )}
        onDragOver={(event) => {
          event.preventDefault();
          event.stopPropagation();
          setTarget(key);
        }}
        onDrop={(event) => {
          event.preventDefault();
          event.stopPropagation();
          setTarget(null);
          onDropRow(zone, index);
        }}
      >
        <div className={cn("h-1 w-full rounded-full", target === key && "bg-primary")} />
      </div>
    </div>
  );
}

function RowView({ row, zone, index, ...props }: Inner & { row: Row; zone: Zone; index: number }) {
  const { design, selection, onDrag, onResize, zoom, dragged, setTarget } = props;
  const marginX = design.page.margin_x;
  const selected = selection?.row === row.id;
  const line = useRef<HTMLDivElement>(null);
  const resize = useRef<{ index: number; x: number; row: Row; gesture: string } | null>(null);
  const total = row.cells.reduce((sum, cell) => sum + cell.width, 0);
  // Une rangée tirée se pose avant ou après celle-ci, selon la moitié visée.
  const rowTarget = (event: React.DragEvent) => {
    const rect = event.currentTarget.getBoundingClientRect();
    return index + (event.clientY > rect.top + rect.height / 2 ? 1 : 0);
  };

  return (
    <div
      style={{ paddingTop: row.before }}
      className="group/row relative"
      onDragOver={(event) => {
        if (!dragged || !line.current) return;
        event.preventDefault();
        event.stopPropagation();
        if (dragged.kind === "row") {
          setTarget(`row:${zone}:${rowTarget(event)}`);
        } else {
          const at = blockTarget(line.current, event.clientX, event.clientY);
          setTarget(`cell:${at.cell}:${at.index}`);
        }
      }}
      onDrop={(event) => {
        if (!dragged || !line.current) return;
        event.preventDefault();
        event.stopPropagation();
        setTarget(null);
        if (dragged.kind === "row") {
          props.onDropRow(zone, rowTarget(event));
        } else {
          const at = blockTarget(line.current, event.clientX, event.clientY);
          props.onDropBlock(at.cell, at.index);
        }
      }}
    >
      {selected && (
        <button
          type="button"
          draggable
          aria-label="Déplacer la rangée"
          title="Tirez pour déplacer la rangée"
          onDragStart={(event) => {
            event.dataTransfer.effectAllowed = "move";
            event.dataTransfer.setData("text/plain", "rangée");
            onDrag({ kind: "row", id: row.id });
          }}
          onDragEnd={() => onDrag(null)}
          className="absolute left-1/2 z-10 flex h-4 w-10 -translate-x-1/2 -translate-y-1/2 cursor-grab items-center justify-center rounded-full bg-primary text-white"
          style={{ top: row.before }}
        >
          <GripHorizontal className="h-3 w-3" aria-hidden="true" />
        </button>
      )}
      <div
        style={{
          margin: row.bleed ? 0 : `0 ${marginX}px`,
          padding: row.bleed ? `${row.padding}px ${marginX}px` : row.padding,
          background: row.fill || undefined,
        }}
        className={cn(
          "outline outline-1 outline-transparent",
          selected ? "outline-primary" : "group-hover/row:outline-line",
        )}
      >
        <div ref={line} className="relative flex" style={{ gap: row.gap }}>
          {row.cells.map((cell, position) => (
            <Fragment key={cell.id}>
              <CellView {...props} row={row} cell={cell} />
              {selected && position < row.cells.length - 1 && (
                // Le bord se tire à la souris ; au clavier, flèches gauche et droite.
                <div
                  role="separator"
                  tabIndex={0}
                  aria-orientation="vertical"
                  aria-label={`Largeur de la colonne ${position + 1}`}
                  aria-valuemin={5}
                  aria-valuemax={95}
                  aria-valuenow={Math.round((cell.width / total) * 100)}
                  className="group/edge absolute -inset-y-1 z-10 flex w-3 cursor-col-resize touch-none justify-center focus-visible:outline-none"
                  style={{
                    left: edge(row, position),
                    transform: "translateX(-50%)",
                  }}
                  onKeyDown={(event) => {
                    const step = { ArrowLeft: -0.01, ArrowRight: 0.01 }[event.key];
                    if (!step) return;
                    event.preventDefault();
                    onResize(row.id, resizeColumns(row, position, step), `edge-${row.id}`);
                  }}
                  onPointerDown={(event) => {
                    event.preventDefault();
                    event.currentTarget.setPointerCapture(event.pointerId);
                    resize.current = {
                      index: position,
                      x: event.clientX,
                      row,
                      gesture: `resize-${event.timeStamp}`,
                    };
                  }}
                  onPointerMove={(event) => {
                    const start = resize.current;
                    if (!start || !line.current) return;
                    const width = line.current.getBoundingClientRect().width || PAGE_WIDTH * zoom;
                    const delta = (event.clientX - start.x) / width;
                    onResize(row.id, resizeColumns(start.row, start.index, delta), start.gesture);
                  }}
                  onPointerUp={() => (resize.current = null)}
                  onPointerCancel={() => (resize.current = null)}
                  onClick={(event) => event.stopPropagation()}
                >
                  <span className="h-full w-0.5 bg-primary group-hover/edge:w-1 group-focus-visible/edge:w-1" />
                </div>
              )}
            </Fragment>
          ))}
        </div>
      </div>
    </div>
  );
}

/** Milieu de l'espace après la colonne `index`, pour des colonnes `flex: n 1 0`. */
function edge(row: Row, index: number): string {
  const total = row.cells.reduce((sum, cell) => sum + cell.width, 0);
  const before = row.cells.slice(0, index + 1).reduce((sum, cell) => sum + cell.width, 0) / total;
  const gaps = (row.cells.length - 1) * row.gap;
  return `calc((100% - ${gaps}px) * ${before} + ${(index + 0.5) * row.gap}px)`;
}

/**
 * Colonne et position visées dans une rangée : la colonne la plus proche, avant
 * le premier bloc dont le milieu est sous le pointeur.
 */
function blockTarget(line: HTMLElement, x: number, y: number): { cell: string; index: number } {
  const away = (element: Element) => {
    const rect = element.getBoundingClientRect();
    return Math.max(rect.left - x, x - rect.right, 0);
  };
  const cells = [...line.querySelectorAll<HTMLElement>(":scope > [data-cell]")];
  const cell = cells.reduce((best, item) => (away(item) < away(best) ? item : best));
  const blocks = [...cell.querySelectorAll(":scope > [data-block]")];
  const index = blocks.findIndex((element) => {
    const rect = element.getBoundingClientRect();
    return y < rect.top + rect.height / 2;
  });
  return { cell: cell.dataset.cell ?? "", index: index < 0 ? blocks.length : index };
}

const VALIGN = { top: "flex-start", middle: "center", bottom: "flex-end" } as const;

function CellView({ row, cell, ...props }: Inner & { row: Row; cell: Cell }) {
  const { selection, onSelect, dragged, onDrag, target, design } = props;
  const rowSelected = selection?.row === row.id;
  const active = selection?.cell === cell.id;
  const accepts = dragged !== null && dragged.kind !== "row";

  const marker = (index: number) =>
    target === `cell:${cell.id}:${index}` && (
      <div className="relative h-0">
        <div className="absolute inset-x-0 -top-0.5 h-1 rounded-full bg-primary" />
      </div>
    );

  return (
    <div
      data-cell={cell.id}
      style={{
        flex: `${cell.width} 1 0`,
        textAlign: cell.align,
        // Les colonnes s'alignent comme à l'impression, sauf pendant la mise en
        // page de la rangée : une colonne vide reste alors visible en entier.
        alignSelf: accepts || (rowSelected && !cell.blocks.length) ? "stretch" : VALIGN[cell.valign],
        overflowWrap: "break-word",
        minHeight: cell.blocks.length ? undefined : 22,
      }}
      className={cn(
        "min-w-0",
        (rowSelected || accepts) && "outline-dashed outline-1 outline-primary/40",
        active && !selection?.block && "bg-primary/10",
      )}
      onClick={(event) => {
        event.stopPropagation();
        onSelect({ row: row.id, cell: cell.id, block: null });
      }}
    >
      {cell.blocks.map((block, index) => {
        const chosen = selection?.block === block.id;
        const choose = () => onSelect({ row: row.id, cell: cell.id, block: block.id });
        return (
          <div
            key={block.id}
            data-block={block.id}
            role="button"
            tabIndex={0}
            aria-label={blockLabel(block)}
            aria-pressed={chosen}
            draggable
            style={{ marginTop: index ? 4 : 0, ...(hasFill(block) ? null : INK) }}
            className={cn(
              "cursor-grab outline outline-1 outline-offset-1 outline-transparent hover:outline-primary/60 focus-visible:outline-primary",
              chosen && "outline-2 outline-primary hover:outline-primary",
              dragged?.kind === "block" && dragged.id === block.id && "opacity-40",
            )}
            onClick={(event) => {
              event.stopPropagation();
              choose();
            }}
            onKeyDown={(event) => {
              if (event.key !== "Enter" && event.key !== " ") return;
              event.preventDefault();
              choose();
            }}
            onDragStart={(event) => {
              event.stopPropagation();
              event.dataTransfer.effectAllowed = "move";
              event.dataTransfer.setData("text/plain", blockLabel(block));
              onDrag({ kind: "block", id: block.id });
            }}
            onDragEnd={() => onDrag(null)}
          >
            {marker(index)}
            <BlockView
              block={block}
              values={props.values}
              known={props.known}
              ink={design.page.color}
            />
          </div>
        );
      })}
      {marker(cell.blocks.length)}
    </div>
  );
}
