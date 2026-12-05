/**
 * Jetons de design de la console — **identiques** à ceux de l'ERP.
 *
 * La console ne crée pas un second langage visuel : elle emprunte les jetons de
 * `frontend/tailwind.config.js` (mêmes neutres, mêmes tailles, mêmes rayons) et
 * ne change qu'**une** chose, la teinte primaire, fixée au vert dans
 * `globals.css`. C'est ce qui la rend reconnaissable en une seconde : violet =
 * espace de travail, vert = administration.
 *
 * Le design reste « flat » : aucune ombre portée, tout repose sur `--line`.
 */
const defaultTheme = require("tailwindcss/defaultTheme");

/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./src/**/*.{js,ts,jsx,tsx}"],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        primary: "hsl(var(--primary-hue) / <alpha-value>)",
        secondary: "hsl(var(--secondary-hue) / <alpha-value>)",
        accent: "hsl(var(--accent-hue) / <alpha-value>)",
        "primary-hover": "hsl(var(--primary-hue) / 0.85)",
        "primary-light": "hsl(var(--primary-hue) / 0.15)",
        "primary-soft": "hsl(var(--primary-hue) / 0.10)",
        "secondary-hover": "hsl(var(--secondary-hue) / 0.85)",

        // --- Neutres sémantiques (clair / sombre via `globals.css`) ---
        ink: "hsl(var(--ink) / <alpha-value>)",
        muted: "hsl(var(--muted) / <alpha-value>)",
        faint: "hsl(var(--faint) / <alpha-value>)",
        ghost: "hsl(var(--ghost) / <alpha-value>)",
        line: "hsl(var(--line) / <alpha-value>)",
        canvas: "hsl(var(--canvas) / <alpha-value>)",
        surface: "hsl(var(--surface) / <alpha-value>)",
        subtle: "hsl(var(--subtle) / <alpha-value>)",
        "neutral-soft": "hsl(var(--neutral-soft) / <alpha-value>)",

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
      /** Échelle typographique unique (cf. plan §7.3). Corps = 13 px. */
      fontSize: {
        micro: ["10px", { lineHeight: "14px" }],
        tiny: ["11px", { lineHeight: "15px" }],
        small: ["12px", { lineHeight: "17px" }],
        body: ["13px", { lineHeight: "20px" }],
        title: ["15px", { lineHeight: "22px" }],
        heading: ["20px", { lineHeight: "28px" }],
        page: ["28px", { lineHeight: "34px" }],
        /** Valeurs de KPI : Source Serif 4, chiffres tabulaires. */
        metric: ["30px", { lineHeight: "34px" }],
      },
      width: {
        sidebar: "232px",
      },
      borderRadius: {
        card: "10px",
        control: "7px",
        chip: "5px",
      },
      fontFamily: {
        /**
         * Deux familles, deux rôles : `sans` pour l'interface (continuité avec
         * l'ERP), `display` pour les titres de page et les valeurs de KPI
         * (registre officiel — la console est un registre d'accès).
         * Le repli dans `var()` est indispensable : si la police n'a pas été
         * chargée, la déclaration entière devient invalide sans lui.
         */
        sans: ["var(--font-open-sans, 'Open Sans')", ...defaultTheme.fontFamily.sans],
        display: [
          "var(--font-source-serif, 'Source Serif 4')",
          "Georgia",
          ...defaultTheme.fontFamily.serif,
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
