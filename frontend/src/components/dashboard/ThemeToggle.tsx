/**
 * Theme Toggle — bascule clair / sombre.
 *
 * Le mode est piloté par `next-themes` (classe `dark` sur `<html>`). Le rendu
 * attend le montage côté client : `resolvedTheme` est inconnu au serveur, et
 * afficher un état par défaut provoquerait un décalage d'hydratation.
 */
"use client";

import { useEffect, useState } from "react";
import { useTheme } from "next-themes";
import { Moon, Sun } from "lucide-react";

import { cn } from "@/lib/utils";

export function ThemeToggle() {
  const { resolvedTheme, setTheme } = useTheme();
  const [mounted, setMounted] = useState(false);

  useEffect(() => setMounted(true), []);

  const isDark = mounted && resolvedTheme === "dark";

  return (
    <button
      type="button"
      role="switch"
      aria-checked={isDark}
      aria-label="Basculer le mode sombre"
      title={isDark ? "Passer en mode clair" : "Passer en mode sombre"}
      onClick={() => setTheme(isDark ? "light" : "dark")}
      className="relative inline-flex h-7 w-12 shrink-0 items-center rounded-full border border-line bg-subtle transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)] focus-visible:ring-offset-1 focus-visible:ring-offset-surface"
    >
      <span
        className={cn(
          "flex h-5 w-5 items-center justify-center rounded-full bg-surface transition-transform duration-200",
          isDark ? "translate-x-6" : "translate-x-1",
        )}
      >
        {isDark ? (
          <Moon className="h-3.5 w-3.5 text-muted" aria-hidden="true" />
        ) : (
          <Sun className="h-3.5 w-3.5 text-warning" aria-hidden="true" />
        )}
      </span>
    </button>
  );
}
