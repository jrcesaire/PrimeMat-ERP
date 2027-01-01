/**
 * Theme Provider — gestion du thème couleur personnalisable.
 *
 * Permet de changer les couleurs primaires/secondaires de l'application
 * via le LocalStorage et le context React.
 */
"use client";

import { createContext, useContext, useEffect, useState } from "react";

import {
  DEFAULT_DISPLAY,
  DISPLAY_KEY,
  parseDisplay,
  type Display,
} from "@/lib/display";

type Theme = {
  primary: string;
  secondary: string;
  accent: string;
};

type ThemeContextType = {
  theme: Theme;
  setTheme: (theme: Theme) => void;
  /** Disposition des écrans : « classic » (défaut), « brume » ou « atelier ». */
  display: Display;
  setDisplay: (display: Display) => void;
};

const defaultTheme: Theme = {
  primary: "250 62% 57%", // violet « GEA ERP »
  secondary: "164 61% 29%", // vert succès
  accent: "33 56% 36%", // ocre alerte
};

/**
 * Teintes trop claires pour du texte blanc ou un libellé, remplacées par la
 * même teinte assombrie. Une palette enregistrée avant ce réglage est convertie
 * à la lecture.
 */
const DARKENED: Record<string, string> = {
  "250 62% 58%": "250 62% 57%",
  "210 100% 50%": "210 100% 39%",
  "142 48% 47%": "142 48% 30%",
  "30 95% 55%": "30 95% 31%",
  "164 61% 33%": "164 61% 29%",
  "33 56% 43%": "33 56% 36%",
};

const darkened = (palette: Theme): Theme => ({
  primary: DARKENED[palette.primary] ?? palette.primary,
  secondary: DARKENED[palette.secondary] ?? palette.secondary,
  accent: DARKENED[palette.accent] ?? palette.accent,
});

const ThemeContext = createContext<ThemeContextType | undefined>(undefined);

/** Clé de la palette. L'ancienne clé `erp-theme` est migrée à la lecture. */
const THEME_KEY = "pm-theme";
const LEGACY_THEME_KEY = "erp-theme";

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  const [theme, setThemeState] = useState<Theme>(defaultTheme);

  const [display, setDisplayState] = useState<Display>(DEFAULT_DISPLAY);

  const apply = (palette: Theme) => {
    const root = document.documentElement;
    // Brume et Atelier ont leurs propres teintes (cf. `globals.css`) : la palette
    // choisie reste mémorisée et revient avec l'affichage classique.
    if (root.dataset.display) {
      for (const name of ["--primary-hue", "--secondary-hue", "--accent-hue"]) {
        root.style.removeProperty(name);
      }
      return;
    }
    root.style.setProperty("--primary-hue", palette.primary);
    root.style.setProperty("--secondary-hue", palette.secondary);
    root.style.setProperty("--accent-hue", palette.accent);
  };

  // Restaurer l'affichage choisi. Le script de `layout.tsx` a déjà posé
  // `data-display` ; la page reste masquée jusqu'ici pour ne pas montrer
  // l'affichage classique une fraction de seconde (cf. `globals.css`).
  useEffect(() => {
    setDisplayState(parseDisplay(document.documentElement.dataset.display));
  }, []);

  useEffect(() => {
    if (display !== "classic") {
      document.documentElement.dataset.displayReady = "";
    }
  }, [display]);

  // Restaurer la palette sauvegardée (nouvelle clé, puis ancienne).
  useEffect(() => {
    const saved =
      localStorage.getItem(THEME_KEY) ?? localStorage.getItem(LEGACY_THEME_KEY);
    if (!saved) {
      apply(defaultTheme);
      return;
    }
    try {
      const parsed = JSON.parse(saved) as Partial<Theme>;
      if (parsed.primary && parsed.secondary) {
        const merged = darkened({ ...defaultTheme, ...parsed });
        setThemeState(merged);
        apply(merged);
        // Migration silencieuse vers la nouvelle clé.
        localStorage.setItem(THEME_KEY, JSON.stringify(merged));
      }
    } catch {
      // Valeur illisible : on conserve la palette par défaut.
    }
  }, []);

  const setTheme = (newTheme: Theme) => {
    const merged = { ...defaultTheme, ...newTheme };
    setThemeState(merged);
    apply(merged);
    localStorage.setItem(THEME_KEY, JSON.stringify(merged));
  };

  const setDisplay = (next: Display) => {
    const root = document.documentElement;
    if (next !== "classic") {
      root.dataset.display = next;
      root.dataset.displayReady = "";
    } else {
      delete root.dataset.display;
      delete root.dataset.displayReady;
    }
    setDisplayState(next);
    apply(theme);
    try {
      localStorage.setItem(DISPLAY_KEY, next);
    } catch {
      // Stockage indisponible : le choix vaut pour la session en cours.
    }
  };

  return (
    <ThemeContext.Provider value={{ theme, setTheme, display, setDisplay }}>
      {children}
    </ThemeContext.Provider>
  );
}

/**
 * Palette de couleurs courante (couleur de marque).
 *
 * Le MODE clair/sombre n'est plus géré ici : il appartient à `next-themes`
 * (cf. `app/providers.tsx`), qui pose la classe `dark` sur `<html>`.
 */
export function usePalette() {
  const context = useContext(ThemeContext);
  if (!context) {
    throw new Error("usePalette must be used within ThemeProvider");
  }
  return context;
}

/** Disposition des écrans choisie par l'utilisateur, et de quoi en changer. */
export function useDisplay() {
  const { display, setDisplay } = usePalette();
  return { display, setDisplay };
}

// Available theme presets
export const themePresets: Record<string, Theme> = {
  default: {
    primary: "250 62% 57%", // violet GEA ERP
    secondary: "164 61% 29%", // vert
    accent: "33 56% 36%", // ocre
  },
  ocean: {
    primary: "210 100% 39%",
    secondary: "197 73% 45%",
    accent: "32 100% 50%",
  },
  forest: {
    primary: "142 48% 30%",
    secondary: "210 50% 50%",
    accent: "34 100% 50%",
  },
  sunset: {
    primary: "30 95% 31%",
    secondary: "0 85% 60%",
    accent: "34 100% 50%",
  },
  royal: {
    primary: "255 73% 48%",
    secondary: "270 70% 55%",
    accent: "34 100% 50%",
  },
};
