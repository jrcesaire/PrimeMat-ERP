/** Panneaux du mode dessin : outils et blocs à gauche, style à droite. */
"use client";

import { useRef } from "react";
import {
  BringToFront,
  Circle,
  Copy,
  Ellipsis,
  FileUp,
  Minus,
  MousePointer2,
  PenTool,
  SendToBack,
  Shapes,
  Spline,
  Square,
  Trash2,
  Ungroup,
  type LucideIcon,
} from "lucide-react";

import {
  CheckField,
  ColorField,
  NumberField,
  PanelSection,
} from "@/components/document-editor/controls";
import type { Tool } from "@/components/document-editor/drawing-layer";
import { Button } from "@/components/ui/button";
import { DRAWN_BLOCKS, type Shape } from "@/lib/drawing";
import { cn } from "@/lib/utils";

const TOOLS: { title: string; items: { key: Tool; label: string; icon: LucideIcon }[] }[] = [
  {
    title: "Outils",
    items: [
      { key: "select", label: "Sélection", icon: MousePointer2 },
      { key: "points", label: "Modifier les points", icon: Spline },
      { key: "pen", label: "Plume", icon: PenTool },
    ],
  },
  {
    title: "Formes",
    items: [
      { key: "rect", label: "Rectangle", icon: Square },
      { key: "ellipse", label: "Ellipse", icon: Circle },
      { key: "line", label: "Trait", icon: Minus },
      { key: "dash", label: "Tirets", icon: Ellipsis },
    ],
  },
];

export const TOOL_HINTS: Record<Tool, string> = {
  select:
    "Cliquez une forme pour la déplacer. Tirez un coin pour changer sa taille, avec Maj pour garder les proportions.",
  points:
    "Tirez un point ou une poignée. Cliquez le contour pour ajouter un point. Alt + clic passe un point de l'angle à la courbe.",
  pen: "Cliquez pour un angle, cliquez et tirez pour une courbe. Maj bloque à 45°, Alt casse la courbe. Cliquez le premier point pour fermer, Entrée pour laisser ouvert.",
  rect: "Tirez sur la page pour dessiner un rectangle. Maj donne un carré.",
  ellipse: "Tirez sur la page pour dessiner une ellipse. Maj donne un cercle.",
  line: "Tirez sur la page pour tracer un trait. Maj le bloque à 45°.",
  dash: "Tirez sur la page pour tracer des tirets. Maj les bloque à 45°.",
};

const ITEM =
  "flex min-h-9 w-full items-center gap-2 rounded-control border px-2 text-left text-body focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]";

export function DrawingTools({
  tool,
  onTool,
  onBlock,
  onImport,
}: {
  tool: Tool;
  onTool: (tool: Tool) => void;
  onBlock: (key: string) => void;
  onImport: (file: File) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <div className="space-y-4">
      {TOOLS.map((group) => (
        <section key={group.title} className="space-y-1.5">
          <h3 className="text-body font-semibold text-ink">{group.title}</h3>
          <div className="grid grid-cols-2 gap-1.5 lg:grid-cols-1">
            {group.items.map(({ key, label, icon: Icon }) => (
              <button
                key={key}
                type="button"
                aria-pressed={tool === key}
                onClick={() => onTool(key)}
                className={cn(
                  ITEM,
                  tool === key
                    ? "border-primary bg-primary text-white"
                    : "border-line bg-surface text-ink hover:bg-subtle",
                )}
              >
                <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                {label}
              </button>
            ))}
          </div>
        </section>
      ))}
      <section className="space-y-1.5">
        <h3 className="text-body font-semibold text-ink">Blocs</h3>
        <div className="grid grid-cols-2 gap-1.5 lg:grid-cols-1">
          {DRAWN_BLOCKS.map((block) => (
            <button
              key={block.key}
              type="button"
              onClick={() => onBlock(block.key)}
              className={cn(ITEM, "border-line bg-surface text-ink hover:bg-subtle")}
            >
              <Shapes className="h-4 w-4 shrink-0 text-muted" aria-hidden="true" />
              {block.label}
            </button>
          ))}
        </div>
      </section>
      <div className="space-y-1">
        <Button
          size="sm"
          variant="outline"
          className="w-full"
          onClick={() => input.current?.click()}
        >
          <FileUp className="h-4 w-4" aria-hidden="true" /> Importer un fichier
        </Button>
        <p className="text-tiny text-muted">
          PNG, JPG ou SVG. Les tracés d&apos;un SVG restent modifiables.
        </p>
        <input
          ref={input}
          type="file"
          accept=".png,.jpg,.jpeg,.svg"
          className="hidden"
          onChange={(event) => {
            const file = event.target.files?.[0];
            event.target.value = "";
            if (file) onImport(file);
          }}
        />
      </div>
    </div>
  );
}

export type ShapeStyle = Pick<Shape, "fill" | "stroke" | "w" | "dash" | "op" | "front" | "pages">;

export function DrawingStyle({
  shape,
  style,
  used,
  snap,
  onSnap,
  onChange,
  onDuplicate,
  onRemove,
  onOrder,
  onUngroup,
}: {
  /** Forme choisie ; sinon les réglages valent pour la prochaine. */
  shape: Shape | null;
  style: ShapeStyle;
  used: string[];
  snap: boolean;
  onSnap: (snap: boolean) => void;
  onChange: (patch: Partial<ShapeStyle>, gesture: string) => void;
  onDuplicate: () => void;
  onRemove: () => void;
  /** Passe la forme au-dessus ou au-dessous des autres. */
  onOrder: (top: boolean) => void;
  onUngroup: () => void;
}) {
  const current = shape ?? style;
  return (
    <div className="space-y-4">
      <PanelSection title={shape ? "Forme choisie" : "Prochaine forme"}>
        {!shape?.image && (
          <>
            <ColorField
              label="Remplissage"
              value={current.fill}
              used={used}
              none="Sans remplissage"
              onChange={(fill) => onChange({ fill }, "fill")}
            />
            <ColorField
              label="Contour"
              value={current.stroke}
              used={used}
              none="Sans contour"
              onChange={(stroke) => onChange({ stroke }, "stroke")}
            />
          </>
        )}
        <div className="grid grid-cols-2 gap-2">
          {!shape?.image && (
            <NumberField
              label="Épaisseur du contour"
              value={current.w}
              min={0.5}
              max={60}
              step={0.5}
              onChange={(w) => onChange({ w }, "w")}
            />
          )}
          <NumberField
            label="Opacité (%)"
            value={current.op}
            min={0}
            max={100}
            step={5}
            onChange={(op) => onChange({ op }, "op")}
          />
        </div>
        <div>
          {!shape?.image && (
            <CheckField
              label="Contour en tirets"
              checked={current.dash}
              onChange={(dash) => onChange({ dash }, "dash")}
            />
          )}
          <CheckField
            label="Devant le texte"
            checked={current.front}
            onChange={(front) => onChange({ front }, "front")}
          />
          <CheckField
            label="Sur toutes les pages"
            checked={current.pages === "all"}
            onChange={(all) => onChange({ pages: all ? "all" : "first" }, "pages")}
          />
        </div>
        {shape && (
          <div className="grid grid-cols-2 gap-2">
            <Button size="sm" variant="outline" onClick={onDuplicate}>
              <Copy className="h-4 w-4" aria-hidden="true" /> Dupliquer
            </Button>
            <Button size="sm" variant="outline" onClick={onRemove}>
              <Trash2 className="h-4 w-4" aria-hidden="true" /> Supprimer
            </Button>
            <Button size="sm" variant="outline" onClick={() => onOrder(true)}>
              <BringToFront className="h-4 w-4" aria-hidden="true" /> Au-dessus
            </Button>
            <Button size="sm" variant="outline" onClick={() => onOrder(false)}>
              <SendToBack className="h-4 w-4" aria-hidden="true" /> Au-dessous
            </Button>
            {shape.group && (
              <Button size="sm" variant="outline" className="col-span-2" onClick={onUngroup}>
                <Ungroup className="h-4 w-4" aria-hidden="true" /> Dissocier le dessin importé
              </Button>
            )}
          </div>
        )}
      </PanelSection>
      <PanelSection title="Dessin">
        <CheckField label="Aimanter à la grille" checked={snap} onChange={onSnap} />
      </PanelSection>
    </div>
  );
}
