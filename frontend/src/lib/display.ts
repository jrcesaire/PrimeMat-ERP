/**
 * Affichage de l'application — la DISPOSITION des écrans.
 *
 * À ne pas confondre avec la palette (`themePresets`) ni avec le mode
 * clair/sombre (`next-themes`) :
 * - `classic` : l'affichage historique, par défaut ;
 * - `brume`   : menu latéral permanent, en-tête flottant, panneau unique ;
 * - `atelier` : modules en haut, sans menu latéral, tableau de bord en mosaïque.
 *
 * Le choix est propre au navigateur, comme la palette et le mode sombre.
 */
export type Display = "classic" | "brume" | "atelier";

export const DEFAULT_DISPLAY: Display = "classic";

/** Clé `localStorage` — lue aussi par le script d'amorçage de `layout.tsx`. */
export const DISPLAY_KEY = "pm-display";

export const DISPLAY_OPTIONS: { key: Display; label: string }[] = [
  { key: "classic", label: "Classique" },
  { key: "brume", label: "Brume" },
  { key: "atelier", label: "Atelier" },
];

/** Toute valeur absente ou inconnue ramène à l'affichage classique. */
export function parseDisplay(value: string | null | undefined): Display {
  return DISPLAY_OPTIONS.find((option) => option.key === value)?.key ?? DEFAULT_DISPLAY;
}
