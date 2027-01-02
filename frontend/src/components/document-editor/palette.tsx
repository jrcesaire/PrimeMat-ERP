/** Éléments à déposer sur la page : glisser, ou cliquer pour les ajouter. */
"use client";

import { GripVertical } from "lucide-react";

import { PALETTE } from "@/lib/document-design";
import type { Dragged } from "@/components/document-editor/page-canvas";

export function Palette({
  onDrag,
  onAdd,
}: {
  onDrag: (dragged: Dragged | null) => void;
  onAdd: (key: string) => void;
}) {
  return (
    <div className="space-y-4">
      <p className="text-small text-muted">
        Glissez un élément dans une colonne, ou cliquez pour l&apos;ajouter à la colonne choisie.
      </p>
      {PALETTE.map((group) => (
        <section key={group.title} className="space-y-1.5">
          <h3 className="text-body font-semibold text-ink">{group.title}</h3>
          <div className="grid grid-cols-2 gap-1.5 lg:grid-cols-1">
            {group.items.map((item) => (
              <button
                key={item.key}
                type="button"
                draggable
                onDragStart={(event) => {
                  event.dataTransfer.effectAllowed = "copy";
                  event.dataTransfer.setData("text/plain", item.label);
                  onDrag({ kind: "new", key: item.key });
                }}
                onDragEnd={() => onDrag(null)}
                onClick={() => onAdd(item.key)}
                className="flex min-h-9 w-full cursor-grab items-center gap-2 rounded-control border border-line bg-surface px-2 text-left text-body text-ink hover:bg-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]"
              >
                <GripVertical className="h-4 w-4 shrink-0 text-faint" aria-hidden="true" />
                {item.label}
              </button>
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}
