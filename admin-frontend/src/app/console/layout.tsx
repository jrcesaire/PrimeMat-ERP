/**
 * Coquille de la console.
 *
 * La garde s'applique **avant** tout rendu de contenu : ni barre latérale, ni
 * données, ni fuite d'écran pour un profil non habilité. Pendant la
 * vérification, un état de chargement neutre occupe la page.
 */
"use client";

import { ErrorAlert } from "@/components/ui/error-alert";
import { LoadingBlock } from "@/components/ui/skeleton";
import { useRequireAdmin } from "@/hooks/useAuth";

import { ConsoleHeader } from "@/components/layout/console-header";
import { ConsoleSidebar } from "@/components/layout/console-sidebar";
import { IdleLock } from "@/components/layout/idle-lock";

export default function ConsoleLayout({ children }: { children: React.ReactNode }) {
  const { user, ready, isLoading } = useRequireAdmin();

  if (isLoading || !ready || !user) {
    return (
      <div className="console-edge flex min-h-screen items-center justify-center bg-canvas px-6">
        <div className="w-full max-w-[320px]">
          <LoadingBlock label="Vérification de vos droits…" />
        </div>
      </div>
    );
  }

  if (!user.is_superuser && !(user.permissions ?? []).includes("admin:view")) {
    return (
      <div className="console-edge flex min-h-screen items-center justify-center bg-canvas px-6">
        <div className="w-full max-w-[420px]">
          <ErrorAlert
            message="Votre profil n'a pas accès à la console d'administration."
            onRetry={() => window.location.assign("/login")}
          />
        </div>
      </div>
    );
  }

  return (
    <div className="console-edge flex min-h-screen bg-canvas">
      <ConsoleSidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <ConsoleHeader user={user} />
        <main className="min-w-0 flex-1 px-5 py-6">{children}</main>
      </div>
      <IdleLock email={user.email} />
    </div>
  );
}
