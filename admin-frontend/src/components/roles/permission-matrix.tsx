/**
 * Matrice module × action — la pièce maîtresse de la console.
 *
 * Une case par couple ressource/action réellement défini côté serveur : aucune
 * case vide n'est cochable, et une action inconnue du client apparaît quand même
 * (elle est ajoutée en dernière colonne, sans code à modifier).
 *
 * Chaque case est une vraie case à cocher avec un libellé (« Consulter —
 * produits ») : la matrice reste utilisable au clavier et au lecteur d'écran.
 */
"use client";

import { useEffect, useRef } from "react";

import { Badge } from "@/components/ui/badge";
import {
  actionLabel,
  moduleIds,
  moduleState,
  selectionCount,
  togglePermission,
  type Matrix,
  type MatrixModule,
} from "@/lib/permissions";
import { cn } from "@/lib/utils";

/** Case à cocher à trois états (cochée / décochée / partielle). */
function TriStateCheckbox({
  state,
  label,
  onChange,
  disabled,
}: {
  state: "all" | "none" | "partial";
  label: string;
  onChange: (checked: boolean) => void;
  disabled?: boolean;
}) {
  const ref = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (ref.current) ref.current.indeterminate = state === "partial";
  }, [state]);

  return (
    <input
      ref={ref}
      type="checkbox"
      checked={state === "all"}
      onChange={(event) => onChange(event.target.checked)}
      aria-label={label}
      disabled={disabled}
      className="h-4 w-4 cursor-pointer accent-[hsl(var(--primary-hue))] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)] disabled:cursor-not-allowed"
    />
  );
}

function ModuleBlock({
  module: group,
  actions,
  selected,
  onChange,
  disabled,
}: {
  module: MatrixModule;
  actions: string[];
  selected: ReadonlySet<number>;
  onChange: (next: number[]) => void;
  disabled?: boolean;
}) {
  const ids = moduleIds(group);
  const checked = ids.filter((id) => selected.has(id)).length;
  const state = moduleState(group, selected);

  return (
    <section className="rounded-card border border-line bg-surface">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-2.5">
        <div className="flex items-center gap-2.5">
          <TriStateCheckbox
            state={state}
            label={`Tout cocher dans ${group.label}`}
            onChange={(next) => {
              const set = new Set(selected);
              for (const id of ids) {
                if (next) set.add(id);
                else set.delete(id);
              }
              onChange([...set].sort((left, right) => left - right));
            }}
            disabled={disabled}
          />
          <h3 className="text-title font-semibold text-ink">{group.label}</h3>
        </div>
        <span
          className={cn("tabular text-small", checked === 0 ? "text-faint" : "text-muted")}
        >
          {checked} / {ids.length}
        </span>
      </header>

      <div className="relative overflow-x-auto">
        <table className="w-full border-collapse text-left">
          <caption className="sr-only">Permissions du module {group.label}</caption>
          <thead>
            <tr className="border-b border-line">
              <th
                scope="col"
                className="sticky left-0 z-10 bg-surface px-4 py-2 text-micro font-semibold uppercase tracking-wide text-faint"
              >
                Ressource
              </th>
              {actions.map((action) => (
                <th
                  key={action}
                  scope="col"
                  className="px-2 py-2 text-center text-micro font-semibold uppercase tracking-wide text-faint"
                >
                  <span title={actionLabel(action)}>{actionLabel(action)}</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {group.rows.map((row) => (
              <tr
                key={row.resource}
                className="border-b border-line last:border-0 hover:bg-subtle"
              >
                <th
                  scope="row"
                  className="sticky left-0 z-10 bg-surface px-4 py-1.5 text-left text-body font-normal text-ink"
                >
                  <span className="flex items-center gap-2">
                    {row.label}
                    <span className="tabular-nums text-micro text-faint">
                      {row.resource}
                    </span>
                  </span>
                </th>
                {actions.map((action) => {
                  const item = row.cells[action];
                  if (!item) {
                    return (
                      <td
                        key={action}
                        className="px-2 py-1.5 text-center text-ghost"
                        aria-hidden="true"
                      >
                        ·
                      </td>
                    );
                  }
                  return (
                    <td key={action} className="px-2 py-1.5 text-center">
                      <input
                        type="checkbox"
                        checked={selected.has(item.id)}
                        onChange={() => onChange(togglePermission(selected, item.id))}
                        aria-label={`${actionLabel(action)} — ${row.label}`}
                        disabled={disabled}
                        className="h-4 w-4 cursor-pointer accent-[hsl(var(--primary-hue))] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)] disabled:cursor-not-allowed"
                      />
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export function PermissionMatrix({
  matrix,
  selected,
  onChange,
  disabled = false,
}: {
  matrix: Matrix;
  selected: ReadonlySet<number>;
  onChange: (next: number[]) => void;
  disabled?: boolean;
}) {
  const counts = selectionCount(matrix, selected);

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-body text-muted">
          <span className="tabular font-medium text-ink">{counts.selected}</span>{" "}
          permission(s) sur{" "}
          <span className="tabular font-medium text-ink">{counts.total}</span>
        </p>
        {selected.size === 0 && (
          <Badge variant="warning">
            Aucune permission : ce rôle ne donne accès à rien
          </Badge>
        )}
      </div>

      {matrix.modules.length === 0 ? (
        <p className="rounded-card border border-line bg-surface px-4 py-6 text-body text-muted">
          Le référentiel de permissions est vide. Vérifiez la synchronisation des
          permissions système.
        </p>
      ) : (
        matrix.modules.map((entry) => (
          <ModuleBlock
            key={entry.key}
            module={entry}
            actions={matrix.actions}
            selected={selected}
            onChange={onChange}
            disabled={disabled}
          />
        ))
      )}
    </div>
  );
}

