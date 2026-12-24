/**
 * Menu d'actions d'une ligne de tableau (lot L1).
 *
 * Alimenté par une liste déclarative : la page décrit les actions
 * (libellé, icône, action, danger), `RowActions` gère l'ouverture, l'arrêt de
 * propagation et l'accessibilité. Un seul rendu, donc un seul comportement
 * dans toute l'application.
 */
"use client";

import { Fragment, useRef } from "react";
import { MoreVertical } from "lucide-react";

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { cn } from "@/lib/utils";

/** Action affichée dans le menu d'une ligne. */
export interface RowAction {
  key: string;
  label: string;
  icon?: React.ReactNode;
  onSelect: () => void;
  /** Style rouge (suppression, annulation). */
  danger?: boolean;
  /** Masquée sans être retirée de la liste (permissions, statut…). */
  hidden?: boolean;
  /** Filet de séparation avant cette action. */
  separatorBefore?: boolean;
}

export function RowActions({
  actions,
  label = "Actions",
}: {
  actions: RowAction[];
  label?: string;
}) {
  /** Action choisie, lancée une fois le menu refermé. */
  const pending = useRef<(() => void) | null>(null);
  const visible = actions.filter((action) => !action.hidden);
  if (visible.length === 0) return null;

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <button
          type="button"
          aria-label={label}
          title={label}
          onClick={(event) => event.stopPropagation()}
          className="inline-flex h-8 w-8 items-center justify-center rounded-control text-muted hover:bg-subtle"
        >
          <MoreVertical className="h-4 w-4" />
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent
        align="end"
        onClick={(event) => event.stopPropagation()}
        // L'action attend que le focus soit revenu sur le bouton du menu : une
        // fenêtre ouverte par l'action l'y ramène alors en se fermant.
        onCloseAutoFocus={() => {
          const run = pending.current;
          pending.current = null;
          if (run) setTimeout(run);
        }}
        className="min-w-44"
      >
        {visible.map((action, index) => (
          <Fragment key={action.key}>
            {action.separatorBefore && index > 0 && <DropdownMenuSeparator />}
            <DropdownMenuItem
              onSelect={() => {
                pending.current = action.onSelect;
              }}
              className={cn(
                "gap-2",
                action.danger && "text-danger focus:bg-danger-soft focus:text-danger",
              )}
            >
              {action.icon}
              <span>{action.label}</span>
            </DropdownMenuItem>
          </Fragment>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
