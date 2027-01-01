/**
 * Sélection multiple de rôles.
 *
 * Affiche le **code** en plus du libellé : c'est le code que la documentation et
 * les diagnostics utilisent, et deux rôles peuvent porter des noms proches.
 * Le rôle système est signalé : il ne s'édite pas (Q-09), seule sa duplication
 * permet de l'adapter.
 */
"use client";

import { Check } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import type { Role } from "@/lib/types";
import { cn } from "@/lib/utils";

export function RolePicker({
  roles,
  selected,
  onChange,
  disabled = false,
}: {
  roles: Role[];
  selected: number[];
  onChange: (ids: number[]) => void;
  disabled?: boolean;
}) {
  const toggle = (roleId: number) => {
    onChange(
      selected.includes(roleId)
        ? selected.filter((id) => id !== roleId)
        : [...selected, roleId],
    );
  };

  if (roles.length === 0) {
    return (
      <p className="text-body text-muted">Aucun rôle disponible pour cette entreprise.</p>
    );
  }

  return (
    <fieldset disabled={disabled} className="flex flex-col gap-1.5">
      <legend className="sr-only">Rôles attribués</legend>
      {roles.map((role) => {
        const checked = selected.includes(role.id);
        return (
          <label
            key={role.id}
            className={cn(
              "flex cursor-pointer items-start gap-3 rounded-control border px-3 py-2 transition-colors",
              checked
                ? "border-primary bg-primary-soft"
                : "border-line hover:bg-subtle",
              disabled && "cursor-not-allowed opacity-60",
            )}
          >
            <span
              className={cn(
                "mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-[4px] border",
                checked ? "border-primary bg-primary text-white" : "border-ghost bg-surface",
              )}
              aria-hidden="true"
            >
              {checked && <Check className="h-3 w-3" strokeWidth={3} />}
            </span>
            <input
              type="checkbox"
              className="sr-only"
              checked={checked}
              onChange={() => toggle(role.id)}
            />
            <span className="min-w-0">
              <span className="flex flex-wrap items-center gap-2">
                <span className="text-body font-medium text-ink">{role.name}</span>
                <span className="tabular-nums text-tiny text-faint">{role.code}</span>
                {role.is_system && <Badge variant="secondary">Système</Badge>}
              </span>
              {role.description && (
                <span className="mt-0.5 block text-small text-muted">
                  {role.description}
                </span>
              )}
            </span>
          </label>
        );
      })}
    </fieldset>
  );
}
