/**
 * Layout racine de la console d'administration.
 *
 * Deux particularités :
 * - `robots: { index: false }` : la console ne doit jamais être indexée ;
 * - les polices sont **embarquées dans le dépôt** (`src/app/fonts`), voir
 *   ci-dessous.
 */
import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";

import "./globals.css";
import { Providers } from "./providers";

/*
 * Polices **auto-hébergées**, fichiers versionnés.
 *
 * `next/font/google` téléchargeait les `.woff2` **pendant le build** : le
 * résultat dépendait du réseau de la machine (poste de développement, chaîne
 * d'intégration, image Docker de production de test), et une coupure faisait
 * échouer la construction ou changer la police sans prévenir. Le fichier
 * est donc dans le dépôt : le build ne fait que le copier dans
 * `/_next/static/media`, avec préchargement et métriques de repli calculées.
 *
 * Sous-ensemble **latin** : l'interface est en français, et c'était déjà le
 * sous-ensemble demandé auparavant (`subsets: ["latin"]`). `next/font/local`
 * n'expose pas d'`unicode-range` par fichier ; ajouter une autre écriture
 * suppose un second appel `localFont` avec sa propre variable.
 *
 * Intervalle de graisse relevé dans le fichier variable : 300–800.
 */
const openSans = localFont({
  src: "./fonts/OpenSans-latin.woff2",
  weight: "300 800",
  style: "normal",
  variable: "--font-open-sans",
  display: "swap",
  fallback: ["system-ui", "Segoe UI", "Arial", "sans-serif"],
  adjustFontFallback: "Arial",
});

export const metadata: Metadata = {
  title: "PrimeMat · Console",
  description:
    "Console d'administration PrimeMat : utilisateurs, rôles, établissements et catalogue par site",
  robots: { index: false, follow: false, nocache: true },
};

export const viewport: Viewport = {
  // La couleur de barre du navigateur suit le thème : une seule valeur laissait
  // une bande claire au-dessus d'une interface sombre.
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#F5F6FA" },
    { media: "(prefers-color-scheme: dark)", color: "#161822" },
  ],
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="fr" suppressHydrationWarning>
      <body
        className={`${openSans.variable} font-sans`}
        suppressHydrationWarning
      >
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
