/**
 * Theme Provider — gestion du thème couleur personnalisable.
 *
 * Permet de changer les couleurs primaires/secondaires de l'application
 * via le LocalStorage et le context React.
 */
"use client";

import { createContext, useContext, useEffect, useState } from "react";

type Theme = {
  primary: string;
  secondary: string;
  accent: string;
};

type ThemeContextType = {
  theme: Theme;
  setTheme: (theme: Theme) => void;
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

  const apply = (palette: Theme) => {
    const root = document.documentElement;
    root.style.setProperty("--primary-hue", palette.primary);
    root.style.setProperty("--secondary-hue", palette.secondary);
    root.style.setProperty("--accent-hue", palette.accent);
  };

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

  return (
    <ThemeContext.Provider value={{ theme, setTheme }}>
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
