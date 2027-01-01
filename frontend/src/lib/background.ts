/**
 * Arrière-plan de l'affichage « Atelier » — choix de l'utilisateur et calcul
 * des voiles qui gardent le texte lisible sur n'importe quelle photo.
 *
 * Comme l'affichage et la palette, le choix est mémorisé sur l'appareil.
 */

export const BACKGROUND_KEY = "pm-background";

export interface DisplayBackground {
  id: string;
  /** Gris (0-255) des zones les plus sombres et les plus claires de l'image. */
  dark: number;
  light: number;
}

/**
 * Gris du voile et gris à atteindre, sous le texte posé sur la page (`page`) et
 * dans les cartes (`card`). Les cibles garantissent un contraste de 4,5:1 avec
 * les textes de `globals.css` (vérifié par `background.test.ts`).
 */
export const LIGHT = { page: { veil: 234, target: 184 }, card: { veil: 255, target: 208 } };
export const DARK = { page: { veil: 19, target: 66 }, card: { veil: 32, target: 62 } };

/** Une carte reste du verre, même sur une image qui n'aurait besoin de rien. */
const MIN_CARD_TINT = 0.55;

/** Opacité minimale d'un voile pour amener un gris donné jusqu'à la cible. */
export function veilOpacity(
  gray: number,
  { veil, target }: { veil: number; target: number },
): number {
  const needed = (target - gray) / (veil - gray);
  // Du bon côté de la cible, le rapport est négatif ou supérieur à 1.
  const done = veil > target ? gray >= target : gray <= target;
  return done ? 0 : Math.ceil(needed * 100) / 100;
}

/** Variables CSS d'une image (cf. `globals.css`, affichage « Atelier »). */
export function backgroundVeils({ dark, light }: Pick<DisplayBackground, "dark" | "light">) {
  const card = (opacity: number) => String(Math.max(MIN_CARD_TINT, opacity));
  return {
    "--veil-light": String(veilOpacity(dark, LIGHT.page)),
    "--tint-light": card(veilOpacity(dark, LIGHT.card)),
    "--veil-dark": String(veilOpacity(light, DARK.page)),
    "--tint-dark": card(veilOpacity(light, DARK.card)),
  };
}

const listeners = new Set<() => void>();
let current: string | null | undefined;

/** Identifiant de l'image choisie, `null` pour le dégradé d'origine. */
export function getBackgroundChoice(): string | null {
  if (current === undefined) {
    try {
      current = localStorage.getItem(BACKGROUND_KEY);
    } catch {
      current = null;
    }
  }
  return current;
}

export function setBackgroundChoice(id: string | null): void {
  current = id;
  try {
    if (id) localStorage.setItem(BACKGROUND_KEY, id);
    else localStorage.removeItem(BACKGROUND_KEY);
  } catch {
    // Stockage indisponible : le choix vaut pour la session en cours.
  }
  listeners.forEach((listener) => listener());
}

export function subscribeBackgroundChoice(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}
