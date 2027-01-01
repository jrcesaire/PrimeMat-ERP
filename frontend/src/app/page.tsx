/**
 * Accueil — lanceur d’applications (grille des modules actifs).
 *
 * L'écran est **calé sur la hauteur de la fenêtre** : en-tête, identité et
 * bandeaux sont fixes, la grille d'applications occupe la place restante et
 * défile seule si elle déborde — la page, elle, ne défile jamais.
 * Le tableau de bord détaillé reste accessible via la tuile dédiée.
 */
"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { isAuthenticated } from "@/lib/auth/auth";
import { AppLauncher } from "@/components/dashboard/AppLauncher";
import { AtelierShell } from "@/components/layout/atelier-header";
import { BrumeShell } from "@/components/layout/brume-shell";
import { useDisplay } from "@/components/providers/theme-provider";
import { Header } from "@/components/layout/header";
import { useCurrentCompany, useCurrentUser } from "@/hooks/useAuth";

export default function HomePage() {
  const router = useRouter();
  const { display } = useDisplay();
  const { data: company } = useCurrentCompany();
  const { data: currentUser } = useCurrentUser();
  // Attend le montage client avant de lire localStorage : le serveur et le
  // premier rendu client produisent le même HTML (pas de mismatch).
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  useEffect(() => {
    if (mounted && !isAuthenticated()) {
      router.push("/login");
    }
  }, [router, mounted]);

  // Jeton « en attente de choix » : aucune donnée métier n'est accessible,
  // l'utilisateur doit d'abord choisir son établissement.
  useEffect(() => {
    if (mounted && currentUser?.requires_agency_selection) {
      router.replace("/select-agency");
    }
  }, [router, mounted, currentUser]);

  if (!mounted || !isAuthenticated()) return null;

  if (display !== "classic") {
    const Shell = display === "brume" ? BrumeShell : AtelierShell;
    return (
      <Shell>
        <div className="flex h-full min-h-0 flex-col">
          <AppLauncher />
        </div>
      </Shell>
    );
  }

  return (
    <div className="flex h-screen flex-col bg-canvas">
      <Header title="Applications" showCompany={false} />
      {/* `min-h-0` autorise la grille à se comprimer ; `overflow-hidden` garantit
          que seul le lanceur défile, jamais la page. */}
      <main className="mx-auto flex min-h-0 w-full max-w-[1212px] flex-1 flex-col gap-4 overflow-hidden px-6 py-5">
        {/* Identité de l'entreprise — deux lignes maximum, hauteur fixe. */}
        {company?.logo ? (
          <div className="flex shrink-0 items-center gap-3">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={company.logo}
              alt={`Logo ${company.name}`}
              className="h-10 w-10 shrink-0 rounded-card object-contain"
            />
            <div className="min-w-0">
              <h1 className="truncate text-title font-bold tracking-tight text-ink">
                {company.name}
              </h1>
              <p className="truncate text-small text-muted">
                Bienvenue — choisissez une application
              </p>
            </div>
          </div>
        ) : (
          <div className="shrink-0">
            <h1 className="text-title font-bold tracking-tight text-ink">
              Applications
            </h1>
            <p className="text-small text-muted">Choisissez une application</p>
          </div>
        )}
        <AppLauncher />
      </main>
    </div>
  );
}
