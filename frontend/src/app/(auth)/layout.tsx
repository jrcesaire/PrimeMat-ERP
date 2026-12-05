/**
 * Layout de la page de connexion — police Poppins, plein écran
 * (la page gère son propre layout en deux panneaux).
 *
 * Poppins est **embarquée** (`src/app/fonts`) : elle n'est plus téléchargée par
 * `next/font/google` au moment du build, donc la page de connexion a la même
 * allure sur le poste de développement et dans l'image de production de test.
 * Poppins n'existe qu'en graisses statiques : un fichier par graisse.
 */
import type { ReactNode } from "react";
import localFont from "next/font/local";

const poppins = localFont({
  src: [
    { path: "../fonts/Poppins-300.woff2", weight: "300", style: "normal" },
    { path: "../fonts/Poppins-400.woff2", weight: "400", style: "normal" },
    { path: "../fonts/Poppins-500.woff2", weight: "500", style: "normal" },
    { path: "../fonts/Poppins-600.woff2", weight: "600", style: "normal" },
    { path: "../fonts/Poppins-700.woff2", weight: "700", style: "normal" },
  ],
  display: "swap",
  fallback: ["system-ui", "Segoe UI", "Arial", "sans-serif"],
  adjustFontFallback: "Arial",
});

export default function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className={`${poppins.className} min-h-screen bg-surface`}>
      {children}
    </div>
  );
}
