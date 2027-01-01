/**
 * Layout racine de l'application.
 *
 * Enveloppe toutes les pages avec :
 * - les providers (React Query, Theme)
 * - les styles globaux (Tailwind)
 */
import type { Metadata } from "next";
import localFont from "next/font/local";
import "./globals.css";

import { Providers } from "./providers";

/*
 * Police de l'application, **auto-hébergée** : le fichier est versionné dans
 * `src/app/fonts` au lieu d'être téléchargé par `next/font/google` pendant le
 * build. Le rendu ne dépend donc plus du réseau de la machine qui construit
 * (poste de développement, intégration, image Docker), et il est identique en
 * local et en production de test.
 *
 * Sous-ensemble latin (interface française), graisses 300 à 800 du fichier
 * variable. La variable CSS alimente `font-sans` (cf. `tailwind.config.js`),
 * donc tout l'ERP en hérite.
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

/*
 * Police des affichages « Brume » et « Atelier » (Figtree, licence OFL),
 * auto-hébergée elle aussi. `preload: false` : elle n'est téléchargée que si
 * l'un d'eux est choisi.
 */
const figtree = localFont({
  src: "./fonts/Figtree-latin.woff2",
  weight: "300 900",
  style: "normal",
  variable: "--font-figtree",
  display: "swap",
  preload: false,
  fallback: ["system-ui", "Segoe UI", "Arial", "sans-serif"],
});

export const metadata: Metadata = {
  title: "GEA ERP",
  description:
    "GEA ERP — gestion commerciale, stock, achats, facturation et comptabilité",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="fr" suppressHydrationWarning>
      <head>
        <script
          id="theme-init"
          dangerouslySetInnerHTML={{
            __html: `(function(){try{var r=document.documentElement;var m=localStorage.getItem("pm-color-mode");if(!m){var l=localStorage.getItem("erp-theme-mode");m=(l==="dark"||l==="light")?l:"system";localStorage.setItem("pm-color-mode",m)}var d=m==="dark"||(m==="system"&&window.matchMedia("(prefers-color-scheme: dark)").matches);r.classList.toggle("dark",d);var v=localStorage.getItem("pm-display");if(v==="brume"||v==="atelier"){r.dataset.display=v;return}var p=localStorage.getItem("pm-theme")||localStorage.getItem("erp-theme");if(p){var t=JSON.parse(p);if(t.primary)r.style.setProperty("--primary-hue",t.primary);if(t.secondary)r.style.setProperty("--secondary-hue",t.secondary);if(t.accent)r.style.setProperty("--accent-hue",t.accent)}}catch(e){}})()`,
          }}
        />
      </head>
      <body className={`${openSans.variable} ${figtree.variable} font-sans`} suppressHydrationWarning>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
