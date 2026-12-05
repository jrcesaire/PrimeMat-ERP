/**
 * Layout des écrans publics de la console (connexion, choix d'établissement).
 *
 * Carte unique, colonne de 400 px : ces écrans n'ont qu'une décision à prendre.
 * Le liseré supérieur vert rappelle en permanence qu'on est dans
 * l'administration, pas dans l'espace de travail.
 */
import { AdminLockup } from "@/components/layout/admin-lockup";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="console-edge flex min-h-screen flex-col bg-canvas">
      <main className="flex flex-1 items-center justify-center px-4 py-10">
        <div className="w-full max-w-[400px]">
          <div className="mb-6 flex justify-center">
            <AdminLockup />
          </div>
          {children}
          <p className="mt-8 text-center text-small text-faint">
            Console réservée aux comptes habilités
          </p>
        </div>
      </main>
    </div>
  );
}
