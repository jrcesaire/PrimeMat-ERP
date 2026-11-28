/**
 * Bascule d'affichage cartes / tableau (lot L1-bis).
 *
 * Contrôle segmenté volontairement compact : il vit dans l'en-tête d'une liste,
 * à côté des actions d'export et d'import. L'icône suffit en petit écran, le
 * libellé réapparaît dès `sm`.
 */
"use client";

import { LayoutGrid, Table2 } from "lucide-react";

import { cn } from "@/lib/utils";
import type { ViewMode } from "@/lib/view-preference";

export function ViewSwitcher({
  value,
  onChange,
  labelCards = "Cartes",
  labelTable = "Tableau",
  className,
}: {
  value: ViewMode;
  onChange: (view: ViewMode) => void;
  labelCards?: string;
  labelTable?: string;
  className?: string;
}) {
  const items = [
    { key: "cards" as ViewMode, label: labelCards, Icon: LayoutGrid },
    { key: "table" as ViewMode, label: labelTable, Icon: Table2 },
  ];

  return (
    <div
      role="group"
      aria-label="Mode d'affichage"
      className={cn(
        "inline-flex items-center rounded-card border border-line bg-surface p-0.5",
        className,
      )}
    >
      {items.map(({ key, label, Icon }) => {
        const active = key === value;
        return (
          <button
            key={key}
            type="button"
            aria-pressed={active}
            title={label}
            onClick={() => onChange(key)}
            className={cn(
              "flex items-center gap-1.5 rounded-control px-2.5 py-1 text-small font-medium transition-colors",
              active ? "bg-primary-soft text-primary" : "text-muted hover:text-ink",
            )}
          >
            <Icon className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">{label}</span>
          </button>
        );
      })}
    </div>
  );
}
