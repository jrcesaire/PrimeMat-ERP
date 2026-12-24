/**
 * Configuration Tailwind — jetons de design « GEA ERP ».
 *
 * Deux familles de couleurs :
 * 1. Thématiques (`primary`/`secondary`/`accent`) pilotées par des variables HSL
 *    que l'utilisateur peut changer (cf. `ThemeSelector`) ;
 * 2. Neutres sémantiques (`ink`, `muted`, `line`, `canvas`, `surface`…) définis
 *    dans `globals.css` et **redéfinis en mode sombre** : les composants écrits
 *    avec ces jetons s'adaptent donc automatiquement aux deux thèmes.
 *
 * Le design de la maquette est « flat » : aucune ombre portée, tout repose sur
 * des bordures de 1 px (`--line`).
 */
const defaultTheme = require("tailwindcss/defaultTheme");

/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./src/**/*.{js,ts,jsx,tsx}",
    "./app/**/*.{js,ts,jsx,tsx}",
  ],
  /**
   * Le mode sombre est piloté par la classe `dark` posée sur `<html>` par
   * `ThemeProvider` (bouton de l'application), **pas** par la préférence
   * système. Sans cette ligne, Tailwind compile `dark:` en
   * `@media (prefers-color-scheme: dark)` : les modales et le sélecteur de
   * thème suivaient alors le système d'exploitation au lieu du bouton, ce qui
   * donnait un champ de saisie sombre au milieu d'une fenêtre claire (et
   * inversement).
   */
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        primary: "hsl(var(--primary-hue) / <alpha-value>)",
        secondary: "hsl(var(--secondary-hue) / <alpha-value>)",
        accent: "hsl(var(--accent-hue) / <alpha-value>)",
        "primary-hover": "hsl(var(--primary-hue) / 0.85)",
        "primary-light": "hsl(var(--primary-hue) / 0.15)",
        "primary-dark": "hsl(var(--primary-hue) / 0.75)",
        "secondary-hover": "hsl(var(--secondary-hue) / 0.85)",
        "secondary-light": "hsl(var(--secondary-hue) / 0.15)",

        // --- Neutres sémantiques (clair / sombre via `globals.css`) ---
        ink: "hsl(var(--ink) / <alpha-value>)",
        muted: "hsl(var(--muted) / <alpha-value>)",
        faint: "hsl(var(--faint) / <alpha-value>)",
        ghost: "hsl(var(--ghost) / <alpha-value>)",
        line: "hsl(var(--line) / <alpha-value>)",
        canvas: "hsl(var(--canvas) / <alpha-value>)",
        surface: "hsl(var(--surface) / <alpha-value>)",
        subtle: "hsl(var(--subtle) / <alpha-value>)",
        /** Pastille neutre : compteurs, codes de journal, étiquettes. */
        "neutral-soft": "hsl(var(--neutral-soft) / <alpha-value>)",
        /** Fond très clair de la couleur primaire (état actif, chips). */
        "primary-soft": "hsl(var(--primary-hue) / 0.10)",

        // --- États ---
        success: "hsl(var(--success) / <alpha-value>)",
        "success-soft": "hsl(var(--success-soft) / <alpha-value>)",
        warning: "hsl(var(--warning) / <alpha-value>)",
        "warning-soft": "hsl(var(--warning-soft) / <alpha-value>)",
        info: "hsl(var(--info) / <alpha-value>)",
        "info-soft": "hsl(var(--info-soft) / <alpha-value>)",
        danger: "hsl(var(--danger) / <alpha-value>)",
        "danger-soft": "hsl(var(--danger-soft) / <alpha-value>)",
      },
      /**
       * Échelle typographique unique (cf. design-diagnostic-and-conventions.md §5.1).
       * Taille de corps = `body` (13 px). Rien en dessous de 12 px : `micro` et
       * `tiny` se distinguent désormais par la casse et l'interlettrage.
       */
      fontSize: {
        /** En-têtes de tableau, eyebrow, intitulés de groupe de navigation. */
        micro: ["12px", { lineHeight: "16px" }],
        /** Pastilles, méta dense, aide sous champ. */
        tiny: ["12px", { lineHeight: "16px" }],
        /** Méta secondaire, contrôles compacts, pagination. */
        small: ["12px", { lineHeight: "17px" }],
        /** Corps par défaut : cellules, champs, boutons, libellés. */
        body: ["13px", { lineHeight: "20px" }],
        /** Titre de carte, de section, de modale. */
        title: ["15px", { lineHeight: "22px" }],
        /** Titre de sous-section, valeur de KPI. */
        heading: ["20px", { lineHeight: "28px" }],
        /** Titre de page — réservé à `PageHeader`. */
        page: ["28px", { lineHeight: "34px" }],
      },
      /** Largeurs structurelles nommées (plus de `w-[228px]`). */
      width: {
        sidebar: "228px",
        search: "312px",
      },
      maxWidth: {
        /** Pastille « site actif » de l'en-tête. */
        site: "140px",
      },
      borderRadius: {
        /** Cartes et panneaux. */
        card: "10px",
        /** Champs, boutons et entrées de navigation. */
        control: "7px",
        /** Pastilles et chips. */
        chip: "5px",
      },
      fontFamily: {
        /**
         * Pile globale. Le repli `"Open Sans"` dans `var()` est **indispensable** :
         * si `next/font` n'a pas chargé la police (build hors ligne, réseau bloqué),
         * `var(--font-open-sans)` est indéfinie et la déclaration entière devient
         * invalide — le navigateur retombait alors sur Times New Roman. Avec le
         * repli, on obtient Open Sans puis, à défaut, la pile système.
         */
        sans: [
          "var(--font-open-sans, 'Open Sans')",
          ...defaultTheme.fontFamily.sans,
        ],
      },
      boxShadow: {
        /** Bordure seule — remplace `shadow-sm` sur les cartes. */
        card: "0 0 0 1px hsl(var(--line))",
        /** Menus et popovers. */
        pop: "0 10px 30px -12px rgb(37 38 61 / 0.22)",
      },
    },
  },
  plugins: [],
};

