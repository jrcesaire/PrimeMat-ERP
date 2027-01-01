/**
 * Layout de la page de connexion — plein écran (la page gère sa propre mise en
 * page). La police est celle de tout l'ERP, Open Sans, héritée du layout racine.
 */
import type { ReactNode } from "react";

export default function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="min-h-screen bg-surface">
      {children}
    </div>
  );
}
