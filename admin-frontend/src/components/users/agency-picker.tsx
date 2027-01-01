/**
 * Sélection des établissements d'un compte, avec l'établissement par défaut.
 *
 * Le défaut n'est pas un détail : c'est le site présélectionné à la connexion.
 * Il ne peut donc être choisi que parmi les établissements **cochés** — le
 * serveur refuse le contraire (`400`), et l'interface ne le propose pas.
 */
"use client";

import { Building2, Check } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import type { Agency } from "@/lib/types";
import { cn } from "@/lib/utils";

export function AgencyPicker({
  agencies,
  selected,
  defaultAgencyId,
  onChange,
  disabled = false,
}: {
  agencies: Agency[];
  selected: number[];
  defaultAgencyId: number | null;
  onChange: (agencyIds: number[], defaultId: number | null) => void;
  disabled?: boolean;
}) {
  const toggle = (agencyId: number) => {
    const next = selected.includes(agencyId)
      ? selected.filter((id) => id !== agencyId)
      : [...selected, agencyId];
    // Le défaut suit la sélection : s'il disparaît, on retombe sur le premier.
    const nextDefault =
      defaultAgencyId && next.includes(defaultAgencyId)
        ? defaultAgencyId
        : (next[0] ?? null);
    onChange(next, nextDefault);
  };

  const setDefault = (agencyId: number) => onChange(selected, agencyId);

  if (agencies.length === 0) {
    return (
      <p className="text-body text-muted">
        Aucun établissement disponible. Créez-en un avant d&apos;affecter ce compte.
      </p>
    );
  }

  return (
    <ul className="flex flex-col gap-1.5">
      {agencies.map((agency) => {
        const checked = selected.includes(agency.id);
        const archived = agency.is_archived === true;
        return (
          <li
            key={agency.id}
            className={cn(
              "rounded-control border px-3 py-2 transition-colors",
              checked ? "border-primary bg-primary-soft" : "border-line",
              archived && "opacity-60",
            )}
          >
            <div className="flex items-start gap-3">
              <button
                type="button"
                role="checkbox"
                aria-checked={checked}
                aria-label={`Affecter à ${agency.name}`}
                disabled={disabled || archived}
                onClick={() => toggle(agency.id)}
                className={cn(
                  "mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-[4px] border",
                  checked ? "border-primary bg-primary text-white" : "border-ghost bg-surface",
                  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]",
                )}
              >
                {checked && <Check className="h-3 w-3" strokeWidth={3} aria-hidden="true" />}
              </button>

              <div className="min-w-0 flex-1">
                <p className="flex flex-wrap items-center gap-2">
                  <Building2 className="h-3.5 w-3.5 text-muted" aria-hidden="true" />
                  <span className="text-body font-medium text-ink">{agency.name}</span>
                  {agency.short_code && (
                    <span className="tabular-nums text-tiny text-faint">
                      {agency.short_code}
                    </span>
                  )}
                  {agency.is_headquarters && <Badge variant="secondary">Siège</Badge>}
                  {archived && <Badge variant="destructive">Archivé</Badge>}
                </p>

                {checked && !archived && (
                  <label className="mt-1.5 flex items-center gap-2 text-small text-muted">
                    <input
                      type="radio"
                      name="default-agency"
                      className="h-3.5 w-3.5 accent-[hsl(var(--primary-hue))]"
                      checked={defaultAgencyId === agency.id}
                      onChange={() => setDefault(agency.id)}
                      disabled={disabled}
                    />
                    Établissement par défaut à la connexion
                  </label>
                )}
              </div>
            </div>
          </li>
        );
      })}
    </ul>
  );
}
