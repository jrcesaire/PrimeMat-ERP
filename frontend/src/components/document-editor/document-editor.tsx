/**
 * Éditeur de modèle de devis : éléments à gauche, page au centre, réglages à
 * droite. Le mode « Dessin » remplace les panneaux par les outils de tracé.
 */
"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, Eye, Minus, Plus, Redo2, Undo2 } from "lucide-react";

import {
  DrawingLayer,
  ShapesLayer,
  type Tool,
} from "@/components/document-editor/drawing-layer";
import {
  DrawingStyle,
  DrawingTools,
  TOOL_HINTS,
  type ShapeStyle,
} from "@/components/document-editor/drawing-panel";
import { Inspector, PageSettings } from "@/components/document-editor/inspector";
import { PageCanvas, type Dragged, type Selection } from "@/components/document-editor/page-canvas";
import { Palette } from "@/components/document-editor/palette";
import { PreviewDialog } from "@/components/document-editor/preview-dialog";
import { Button, buttonVariants } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm";
import { Input } from "@/components/ui/input";
import { Notice } from "@/components/ui/notice";
import { Select } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs } from "@/components/ui/tabs";
import { useDesignHistory } from "@/hooks/useDesignHistory";
import {
  useEditorData,
  useSaveDraft,
  useTemplateDraft,
  useWatermark,
  type TemplateDraft,
} from "@/hooks/useDocumentDesign";
import { serverMessage } from "@/lib/expenses";
import { useLeaveGuard } from "@/lib/leave-guard";
import {
  createRow,
  findBlock,
  findRow,
  insertBlock,
  insertRow,
  MAX_COLUMNS,
  moveBlock,
  moveRow,
  newId,
  PAGE_WIDTH,
  paletteBlock,
  removeBlock,
  updateRow,
  usedColors,
  type Design,
  type DesignField,
  type DesignValues,
  type Zone,
} from "@/lib/document-design";
import {
  DRAWN_BLOCKS,
  groupOf,
  rectPoints,
  removePoint,
  translate,
  type Point,
  type Shape,
} from "@/lib/drawing";
import { readImage } from "@/lib/image-file";
import { importSvg } from "@/lib/svg-import";
import { cn } from "@/lib/utils";

const EXIT = "/dashboard/settings/documents";

export function DocumentEditor({ templateKey }: { templateKey: string }) {
  const draft = useTemplateDraft(templateKey);
  const data = useEditorData();

  if (draft.isError || data.isError) {
    const missing =
      (draft.error as { response?: { status?: number } } | null)?.response?.status === 404;
    return (
      <div className="space-y-4">
        <Notice tone="danger">
          {missing
            ? "Ce modèle n'existe plus."
            : serverMessage(draft.error ?? data.error, "Le modèle n'a pas pu être chargé.")}
        </Notice>
        <div className="flex gap-2">
          {!missing && (
            <Button
              onClick={() => {
                void draft.refetch();
                void data.refetch();
              }}
            >
              Réessayer
            </Button>
          )}
          <Link href={EXIT} className={buttonVariants({ variant: "outline" })}>
            Retour aux paramètres
          </Link>
        </div>
      </div>
    );
  }
  if (!draft.data || !data.data) {
    return (
      <div aria-busy="true" className="space-y-4">
        <Skeleton className="h-12 w-full" />
        <Skeleton className="h-[70vh] w-full" />
      </div>
    );
  }
  return (
    <Editor
      savedKey={templateKey.startsWith("perso_") ? templateKey : null}
      origin={templateKey}
      initial={draft.data}
      known={data.data.fields}
      values={data.data.values}
    />
  );
}

const DEFAULT_STYLE: ShapeStyle = {
  fill: "#1f7fc4",
  stroke: "",
  w: 2,
  dash: false,
  op: 100,
  front: false,
  pages: "first",
};

const isTyping = (target: EventTarget | null) =>
  target instanceof HTMLElement &&
  (target.isContentEditable || Boolean(target.closest("input, textarea, select, [role=dialog]")));

function Editor({
  savedKey,
  origin,
  initial,
  known,
  values,
}: {
  /** Clé du modèle modifié ; `null` pour un nouveau. */
  savedKey: string | null;
  origin: string;
  initial: TemplateDraft;
  known: DesignField[];
  values: DesignValues;
}) {
  const router = useRouter();
  const save = useSaveDraft();
  const watermark = useWatermark();
  const { design, change, undo, redo, canUndo, canRedo } = useDesignHistory(initial.design);
  const [name, setName] = useState(
    savedKey ? initial.name : initial.name ? `${initial.name} (copie)` : "Nouveau modèle",
  );
  const [base, setBase] = useState(initial.base);
  const [saved, setSaved] = useState({ design: initial.design, name, base });
  const dirty = design !== saved.design || name !== saved.name || base !== saved.base;
  const confirm = useConfirm();
  useLeaveGuard(dirty, async () => {
    const { confirmed } = await confirm({
      title: "Quitter sans enregistrer ?",
      description: "Les modifications de ce modèle seront perdues.",
      confirmLabel: "Quitter",
      cancelLabel: "Rester",
      tone: "danger",
    });
    return confirmed;
  });

  const [mode, setMode] = useState<"layout" | "drawing">("layout");
  const [panel, setPanel] = useState<"element" | "page">("element");
  const [selection, setSelection] = useState<Selection | null>(null);
  const [dragged, setDragged] = useState<Dragged | null>(null);
  const [tool, setTool] = useState<Tool>("select");
  const [shapeId, setShapeId] = useState<string | null>(null);
  const [activePoint, setActivePoint] = useState<number | null>(null);
  const [style, setStyle] = useState<ShapeStyle>(DEFAULT_STYLE);
  const [snap, setSnap] = useState(false);
  const [preview, setPreview] = useState(false);
  const [message, setMessage] = useState<{ tone: "success" | "danger"; text: string } | null>(null);

  // La page s'ajuste à la largeur disponible tant qu'aucun zoom n'est choisi.
  const stage = useRef<HTMLDivElement>(null);
  const [fit, setFit] = useState(0.8);
  const [chosenZoom, setChosenZoom] = useState<number | null>(null);
  const zoom = chosenZoom ?? fit;
  useEffect(() => {
    const element = stage.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) => {
      setFit(Math.min(1, Math.max(0.3, (entry.contentRect.width - 8) / PAGE_WIDTH)));
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const shape = design.shapes.find((item) => item.id === shapeId) ?? null;
  const used = usedColors(design);

  const refuseItems = () =>
    setMessage({ tone: "danger", text: "Le tableau des articles reste dans le corps du devis." });
  const isItems = (id: string) => findBlock(design, id)?.block.type === "items";

  // ------------------------------------------------------------------ //
  // Mise en page
  // ------------------------------------------------------------------ //
  /** Chrome annule un glissement si la page change pendant son démarrage. */
  const startDrag = (next: Dragged | null) => {
    if (next) setTimeout(() => setDragged(next), 0);
    else setTimeout(() => setDragged(null), 0);
  };

  const select = (next: Selection | null) => {
    setSelection(next);
    if (next) setPanel("element");
  };

  /** Choisit le bloc une fois posé, où qu'il soit. */
  const selectBlock = (next: Design, id: string) => {
    const place = findBlock(next, id);
    if (place) select({ row: place.row.id, cell: place.cell.id, block: id });
  };

  const dropBlock = (cellId: string, index: number) => {
    if (!dragged || dragged.kind === "row") return;
    setDragged(null);
    if (dragged.kind === "new") {
      const block = paletteBlock(dragged.key);
      if (!block) return;
      const next = insertBlock(design, cellId, index, block);
      change(() => next);
      selectBlock(next, block.id);
      return;
    }
    const next = moveBlock(design, dragged.id, cellId, index);
    if (next === design) {
      if (isItems(dragged.id) && findBlock(design, dragged.id)?.cell.id !== cellId) refuseItems();
      return;
    }
    change(() => next);
    selectBlock(next, dragged.id);
  };

  const dropRow = (zone: Zone, index: number) => {
    if (!dragged) return;
    setDragged(null);
    if (dragged.kind === "new") {
      const block = paletteBlock(dragged.key);
      if (!block) return;
      const row = createRow();
      row.cells[0].blocks = [block];
      const next = insertRow(design, zone, index, row);
      change(() => next);
      selectBlock(next, block.id);
      return;
    }
    const place = dragged.kind === "block" ? findBlock(design, dragged.id) : null;
    // Seul dans sa rangée, un bloc l'emmène avec lui plutôt que de la vider.
    const alone = place && place.row.cells.flatMap((cell) => cell.blocks).length === 1;
    let next: Design;
    if (dragged.kind === "row") next = moveRow(design, dragged.id, zone, index);
    else if (alone) next = moveRow(design, place.row.id, zone, index);
    else if (isItems(dragged.id) && zone !== "body") next = design;
    else {
      const row = createRow();
      next = moveBlock(insertRow(design, zone, index, row), dragged.id, row.cells[0].id, 0);
    }
    if (next === design) {
      const items =
        dragged.kind === "block"
          ? isItems(dragged.id)
          : findRow(design, dragged.id)?.row.cells.some((cell) =>
              cell.blocks.some((block) => block.type === "items"),
            );
      if (items && zone !== "body") refuseItems();
      return;
    }
    change(() => next);
    if (dragged.kind === "block") selectBlock(next, dragged.id);
  };

  const addBlock = (key: string) => {
    const block = paletteBlock(key);
    if (!block) return;
    const row = selection && findRow(design, selection.row)?.row;
    const cell = row?.cells.find((item) => item.id === selection?.cell);
    let next: Design;
    if (cell) {
      const at = cell.blocks.findIndex((item) => item.id === selection?.block);
      next = insertBlock(design, cell.id, at < 0 ? cell.blocks.length : at + 1, block);
    } else {
      const fresh = createRow();
      fresh.cells[0].blocks = [block];
      next = insertRow(design, "body", design.body.length, fresh);
    }
    change(() => next);
    selectBlock(next, block.id);
  };

  const addRow = (columns: number) => {
    const row = createRow(columns);
    const place = selection && findRow(design, selection.row);
    change((d) =>
      insertRow(d, place ? place.zone : "body", place ? place.index + 1 : d.body.length, row),
    );
    select({ row: row.id, cell: row.cells[0].id, block: null });
  };

  // ------------------------------------------------------------------ //
  // Dessin
  // ------------------------------------------------------------------ //
  const createShape = (pts: Point[], closed: boolean): Shape => {
    const stroke = style.stroke || (closed ? "" : style.fill || "#1d2433");
    return { ...style, id: newId(), pts, closed, stroke, fill: closed ? style.fill : "", image: "", group: "" };
  };
  const addShapes = (shapes: Shape[]) => {
    if (!shapes.length) return;
    change((d) => ({ ...d, shapes: [...d.shapes, ...shapes] }));
    setShapeId(shapes[0].id);
    setActivePoint(null);
    setTool("select");
  };
  const changeShapes = (update: (shapes: Shape[]) => Shape[], gesture?: string) =>
    change((d) => ({ ...d, shapes: update(d.shapes) }), gesture);

  const changeStyle = (patch: Partial<ShapeStyle>, gesture: string) => {
    if (!shape) {
      setStyle((current) => ({ ...current, ...patch }));
      return;
    }
    // Opacité, plan et pages valent pour tout un dessin importé ; les couleurs
    // et le contour ne touchent que la forme choisie.
    const whole = ["op", "front", "pages"].includes(gesture);
    const ids = new Set((whole ? groupOf(design.shapes, shape) : [shape]).map((item) => item.id));
    changeShapes(
      (list) => list.map((item) => (ids.has(item.id) ? { ...item, ...patch } : item)),
      `${shape.id}-${gesture}`,
    );
  };

  const importFile = async (file: File) => {
    setMessage(null);
    const group = newId();
    const look = { dash: false, front: false, pages: "first" as const, image: "", group };
    try {
      if (file.type === "image/svg+xml" || /\.svg$/i.test(file.name)) {
        if (file.size > 2_000_000) throw new Error("Ce fichier SVG est trop lourd (2 Mo au plus).");
        const shapes = importSvg(await file.text());
        if (!shapes.length) throw new Error("Aucun tracé lisible dans ce fichier SVG.");
        addShapes(shapes.map((item) => ({ ...look, ...item, id: newId() })));
      } else {
        const { src, width, height } = await readImage(file);
        const ratio = Math.min(1, 300 / Math.max(width, height));
        addShapes([
          {
            ...look,
            id: newId(),
            pts: rectPoints({ x: 60, y: 60 }, { x: 60 + width * ratio, y: 60 + height * ratio }),
            closed: true,
            fill: "",
            stroke: "",
            w: 1,
            op: 100,
            image: src,
            group: "",
          },
        ]);
      }
    } catch (reason) {
      setMessage({ tone: "danger", text: (reason as Error).message });
    }
  };

  const duplicateShape = () => {
    if (!shape) return;
    const group = shape.group && newId();
    addShapes(
      groupOf(design.shapes, shape).map((item) => ({
        ...item,
        id: newId(),
        group,
        pts: translate(item.pts, 20, 20),
      })),
    );
  };

  const removeShape = () => {
    if (!shape) return;
    const ids = new Set(groupOf(design.shapes, shape).map((item) => item.id));
    changeShapes((list) => list.filter((item) => !ids.has(item.id)));
    setShapeId(null);
    setActivePoint(null);
  };

  const orderShape = (top: boolean) => {
    if (!shape) return;
    const ids = new Set(groupOf(design.shapes, shape).map((item) => item.id));
    changeShapes((list) => {
      const moved = list.filter((item) => ids.has(item.id));
      const others = list.filter((item) => !ids.has(item.id));
      return top ? [...others, ...moved] : [...moved, ...others];
    });
  };

  const switchMode = (next: "layout" | "drawing") => {
    setMode(next);
    setSelection(null);
    setShapeId(null);
    setActivePoint(null);
    setTool("select");
  };

  // ------------------------------------------------------------------ //
  // Clavier
  // ------------------------------------------------------------------ //
  const onKey = (event: KeyboardEvent) => {
    if (isTyping(event.target) || preview) return;
    const key = event.key.toLowerCase();
    const step = event.shiftKey ? 10 : 1;
    const arrows: Record<string, [number, number]> = {
      arrowleft: [-step, 0],
      arrowright: [step, 0],
      arrowup: [0, -step],
      arrowdown: [0, step],
    };
    if (event.ctrlKey || event.metaKey) {
      if (key === "z") (event.shiftKey ? redo : undo)();
      else if (key === "y") redo();
      else return;
    } else if (key === "escape") {
      setSelection(null);
      setShapeId(null);
      setActivePoint(null);
      if (mode === "drawing") setTool("select");
    } else if (key === "delete" || key === "backspace") {
      if (mode === "drawing" && shape) {
        if (tool === "points" && activePoint !== null) {
          const pts = removePoint(shape, activePoint);
          if (pts) {
            changeShapes((list) =>
              list.map((item) => (item.id === shape.id ? { ...item, pts } : item)),
            );
          }
          setActivePoint(null);
        } else removeShape();
      } else if (mode === "layout" && selection?.block) {
        const id = selection.block;
        change((d) => removeBlock(d, id));
        if (!isItems(id)) setSelection({ ...selection, block: null });
      } else return;
    } else if (arrows[key] && mode === "drawing" && shape) {
      const [dx, dy] = arrows[key];
      const ids = new Set(groupOf(design.shapes, shape).map((item) => item.id));
      changeShapes(
        (list) =>
          list.map((item) =>
            ids.has(item.id) ? { ...item, pts: translate(item.pts, dx, dy) } : item,
          ),
        `nudge-${shape.id}`,
      );
    } else return;
    event.preventDefault();
  };
  const keyHandler = useRef(onKey);
  useEffect(() => {
    keyHandler.current = onKey;
  });
  useEffect(() => {
    const listen = (event: KeyboardEvent) => keyHandler.current(event);
    window.addEventListener("keydown", listen);
    return () => window.removeEventListener("keydown", listen);
  }, []);

  // ------------------------------------------------------------------ //
  // Enregistrement
  // ------------------------------------------------------------------ //
  const submit = async () => {
    setMessage(null);
    if (!name.trim()) {
      setMessage({ tone: "danger", text: "Donnez un nom au modèle." });
      return;
    }
    const sent = { design, name, base };
    try {
      const key = await save.mutateAsync({ key: savedKey, draft: { ...sent, name: name.trim() } });
      setSaved(sent);
      if (savedKey) {
        setMessage({ tone: "success", text: "Modèle enregistré." });
      } else {
        router.replace(`${EXIT}/modeles/${key}`);
      }
    } catch (error) {
      setMessage({
        tone: "danger",
        text: serverMessage(error, "Le modèle n'a pas été enregistré. Réessayez."),
      });
    }
  };

  const drawing = mode === "drawing";
  const setZoomBy = (step: number) =>
    setChosenZoom(Math.min(2, Math.max(0.3, Math.round((zoom + step) * 10) / 10)));

  return (
    <div className="flex flex-col gap-4">
      <div className="-mt-6 space-y-3 border-b border-line bg-canvas py-3 lg:sticky lg:-top-6 lg:z-40">
        <div className="flex flex-wrap items-center gap-2">
          <Link
            href={EXIT}
            aria-label="Retour aux paramètres"
            title="Retour aux paramètres"
            className={buttonVariants({ variant: "outline", size: "icon" })}
          >
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          </Link>
          <h1 className="sr-only">{savedKey ? "Modifier un modèle" : "Nouveau modèle"}</h1>
          <Input
            aria-label="Nom du modèle"
            className="w-full sm:w-60"
            maxLength={80}
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
          <div role="group" aria-label="Mode" className="flex">
            {(
              [
                ["layout", "Mise en page"],
                ["drawing", "Dessin"],
              ] as const
            ).map(([key, label], index) => (
              <Button
                key={key}
                variant={mode === key ? "default" : "outline"}
                aria-pressed={mode === key}
                className={index ? "rounded-l-none" : "rounded-r-none"}
                onClick={() => mode !== key && switchMode(key)}
              >
                {label}
              </Button>
            ))}
          </div>
          <div className="flex gap-1">
            <Button
              size="icon"
              variant="outline"
              aria-label="Annuler"
              title="Annuler (Ctrl+Z)"
              disabled={!canUndo}
              onClick={undo}
            >
              <Undo2 className="h-4 w-4" aria-hidden="true" />
            </Button>
            <Button
              size="icon"
              variant="outline"
              aria-label="Rétablir"
              title="Rétablir (Ctrl+Y)"
              disabled={!canRedo}
              onClick={redo}
            >
              <Redo2 className="h-4 w-4" aria-hidden="true" />
            </Button>
          </div>
          <div role="group" aria-label="Zoom" className="flex items-center gap-1">
            <Button
              size="icon"
              variant="outline"
              aria-label="Réduire"
              disabled={zoom <= 0.3}
              onClick={() => setZoomBy(-0.1)}
            >
              <Minus className="h-4 w-4" aria-hidden="true" />
            </Button>
            <Button
              variant="ghost"
              className="w-16 px-0 tabular-nums"
              title="Ajuster à la largeur"
              aria-label={`Zoom ${Math.round(zoom * 100)} %, ajuster à la largeur`}
              onClick={() => setChosenZoom(null)}
            >
              {Math.round(zoom * 100)} %
            </Button>
            <Button
              size="icon"
              variant="outline"
              aria-label="Agrandir"
              disabled={zoom >= 2}
              onClick={() => setZoomBy(0.1)}
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
            </Button>
          </div>
          <div className="flex gap-2 sm:ml-auto">
            <Button variant="outline" onClick={() => setPreview(true)}>
              <Eye className="h-4 w-4" aria-hidden="true" /> Aperçu imprimé
            </Button>
            <Button
              loading={save.isPending}
              disabled={Boolean(savedKey) && !dirty}
              onClick={() => void submit()}
            >
              Enregistrer
            </Button>
          </div>
        </div>
        {message && !(message.tone === "success" && dirty) && (
          <Notice tone={message.tone}>{message.text}</Notice>
        )}
      </div>

      <div className="grid gap-5 lg:grid-cols-[210px_minmax(0,1fr)_290px] lg:items-start">
        <aside
          aria-label={drawing ? "Outils de dessin" : "Éléments"}
          className="lg:sticky lg:top-16 lg:max-h-[calc(100dvh-13rem)] lg:overflow-y-auto lg:pr-1"
        >
          {drawing ? (
            <DrawingTools
              tool={tool}
              onTool={(next) => {
                setTool(next);
                setActivePoint(null);
                // « Modifier les points » porte sur la forme déjà choisie.
                if (next !== "points" && next !== "select") setShapeId(null);
              }}
              onBlock={(key) => {
                const block = DRAWN_BLOCKS.find((item) => item.key === key);
                if (block) addShapes([createShape(structuredClone(block.pts), true)]);
              }}
              onImport={(file) => void importFile(file)}
            />
          ) : (
            <div className="space-y-4">
              <section className="space-y-1.5">
                <h3 className="text-body font-semibold text-ink">Ajouter une rangée</h3>
                <p className="text-small text-muted">Nombre de colonnes :</p>
                <div className="grid grid-cols-9 gap-1 lg:grid-cols-5">
                  {Array.from({ length: MAX_COLUMNS }, (_, index) => (
                    <Button
                      key={index}
                      size="sm"
                      variant="outline"
                      className="px-0"
                      aria-label={`Ajouter une rangée de ${index + 1} colonne${index ? "s" : ""}`}
                      onClick={() => addRow(index + 1)}
                    >
                      {index + 1}
                    </Button>
                  ))}
                </div>
              </section>
              <Palette onDrag={startDrag} onAdd={addBlock} />
            </div>
          )}
        </aside>

        <div className="min-w-0 space-y-2">
          {drawing && (
            <p role="status" className="min-h-10 text-small text-muted">
              {TOOL_HINTS[tool]}
            </p>
          )}
          <div ref={stage} className="overflow-x-auto overflow-y-hidden pb-4 lg:pl-20">
            <PageCanvas
              design={design}
              values={values}
              known={known}
              watermark={watermark.data}
              zoom={zoom}
              selection={selection}
              onSelect={select}
              dragged={dragged}
              onDrag={startDrag}
              onDropBlock={dropBlock}
              onDropRow={dropRow}
              onResize={(rowId, cells, gesture) =>
                change((d) => updateRow(d, rowId, { cells }), gesture)
              }
              locked={drawing}
              back={<ShapesLayer shapes={design.shapes} front={false} />}
              front={
                <>
                  <ShapesLayer shapes={design.shapes} front />
                  {drawing && (
                    <DrawingLayer
                      shapes={design.shapes}
                      onChange={changeShapes}
                      tool={tool}
                      onTool={setTool}
                      selected={shapeId}
                      onSelect={setShapeId}
                      activePoint={activePoint}
                      onActivePoint={setActivePoint}
                      snap={snap}
                      create={createShape}
                    />
                  )}
                </>
              }
            />
          </div>
        </div>

        <aside
          aria-label="Réglages"
          className={cn(
            "rounded-card border border-line bg-surface p-4",
            "lg:sticky lg:top-16 lg:max-h-[calc(100dvh-13rem)] lg:overflow-y-auto",
          )}
        >
          {drawing ? (
            <DrawingStyle
              shape={shape}
              style={style}
              used={used}
              snap={snap}
              onSnap={setSnap}
              onChange={changeStyle}
              onDuplicate={duplicateShape}
              onRemove={removeShape}
              onOrder={orderShape}
              onUngroup={() =>
                changeShapes((list) =>
                  list.map((item) =>
                    item.group && item.group === shape?.group ? { ...item, group: "" } : item,
                  ),
                )
              }
            />
          ) : (
            <div className="space-y-4">
              <Tabs
                value={panel}
                onChange={setPanel}
                items={[
                  { key: "element", label: "Élément" },
                  { key: "page", label: "En-tête, pied, page" },
                ]}
              />
              {panel === "element" ? (
                <Inspector
                  design={design}
                  known={known}
                  selection={selection}
                  onSelect={select}
                  change={change}
                />
              ) : (
                <>
                  <PageSettings design={design} known={known} change={change} />
                  <div className="space-y-1 border-t border-line pt-4">
                    <label htmlFor="template-base" className="block text-body font-semibold text-ink">
                      Autres documents
                    </label>
                    <p className="text-small text-muted">
                      Ce modèle sert aux devis. Factures, commandes, bons de livraison et reçus
                      s&apos;impriment avec :
                    </p>
                    <Select
                      id="template-base"
                      value={base}
                      onChange={(event) => setBase(event.target.value)}
                    >
                      <option value="modele_1">Modèle 1</option>
                      <option value="modele_2">Modèle 2</option>
                      <option value="modele_3">Modèle 3</option>
                    </Select>
                  </div>
                </>
              )}
            </div>
          )}
        </aside>
      </div>

      {origin !== "vierge" && !savedKey && (
        <p className="text-small text-muted">
          Vous modifiez une copie : le modèle d&apos;origine reste inchangé.
        </p>
      )}
      {preview && <PreviewDialog design={design} onClose={() => setPreview(false)} />}
    </div>
  );
}
