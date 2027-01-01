/**
 * Choix de l'affichage — disposition classique ou « Brume ».
 *
 * Indépendant de la palette (`ThemeSelector`) et du mode sombre
 * (`ThemeToggle`). Le changement est immédiat et sans rechargement : on peut
 * passer de l'un à l'autre autant de fois qu'on veut.
 */
"use client";

import { useDisplay } from "@/components/providers/theme-provider";
import { DISPLAY_OPTIONS } from "@/lib/display";
import { cn } from "@/lib/utils";

export function DisplaySelector() {
  const { display, setDisplay } = useDisplay();

  return (
    <div>
      <p className="mb-1 text-tiny text-muted" id="display-selector-label">
        Affichage
      </p>
      <div
        role="group"
        aria-labelledby="display-selector-label"
        className="flex gap-1 rounded-control bg-subtle p-1"
      >
        {DISPLAY_OPTIONS.map((option) => (
          <button
            key={option.key}
            type="button"
            aria-pressed={display === option.key}
            onClick={() => setDisplay(option.key)}
            className={cn(
              "h-8 flex-1 rounded-chip text-body font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]",
              display === option.key
                ? "bg-surface text-ink shadow-card"
                : "text-muted hover:text-ink",
            )}
          >
            {option.label}
          </button>
        ))}
      </div>
    </div>
  );
}
