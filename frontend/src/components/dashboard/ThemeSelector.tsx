/**
 * Theme Selector — choix de la palette de couleurs (couleur de marque).
 *
 * Le mode clair/sombre est un contrôle distinct (`ThemeToggle`). Ce sélecteur
 * ne change que la teinte : violet par défaut, puis quatre variantes.
 */
"use client";

import { Paintbrush } from "lucide-react";

import {
  themePresets,
  usePalette,
} from "@/components/providers/theme-provider";

export function ThemeSelector() {
  const { theme, setTheme } = usePalette();

  const current =
    Object.keys(themePresets).find(
      (key) =>
        themePresets[key].primary === theme.primary &&
        themePresets[key].secondary === theme.secondary,
    ) ?? "default";

  return (
    <label className="flex items-center gap-2">
      <Paintbrush className="h-4 w-4 shrink-0 text-muted" aria-hidden="true" />
      <span className="sr-only">Palette de couleurs</span>
      <select
        value={current}
        onChange={(event) => setTheme(themePresets[event.target.value])}
        className="h-8 w-full rounded-control border border-line bg-surface px-2 text-body text-ink transition-colors focus:border-primary focus:outline-none focus:ring-2 focus:ring-[var(--btn-ring)]"
      >
        <option value="default">Violet (défaut)</option>
        <option value="ocean">Océan</option>
        <option value="forest">Forêt</option>
        <option value="sunset">Coucher de soleil</option>
        <option value="royal">Royal</option>
      </select>
    </label>
  );
}
