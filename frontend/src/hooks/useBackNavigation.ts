/**
 * Retour à l'écran précédent, avec repli sur le lanceur d'applications.
 */
"use client";

import { useEffect, useRef } from "react";
import { usePathname, useRouter } from "next/navigation";

import { backClosesScreen } from "@/components/ui/form-screen";
import { canLeave } from "@/lib/leave-guard";

/** Écran de repli quand il n'y a aucun écran précédent dans l'application. */
const FALLBACK_ROUTE = "/";

export function useBackNavigation(): () => void {
  const router = useRouter();
  const pathname = usePathname();

  // Navigations effectuées DANS l'application depuis l'affichage de l'en-tête.
  // Distingue un vrai « écran précédent » d'un accès direct (lien partagé,
  // nouvel onglet) derrière lequel il n'y a rien à retrouver.
  const inAppDepth = useRef(0);
  const previousPathname = useRef<string | null>(null);

  useEffect(() => {
    if (
      previousPathname.current !== null &&
      previousPathname.current !== pathname
    ) {
      inAppDepth.current += 1;
    }
    previousPathname.current = pathname;
  }, [pathname]);

  const goBack = () => {
    if (inAppDepth.current === 0) {
      router.push(FALLBACK_ROUTE);
      return;
    }
    router.back();
  };

  return () => {
    // Un formulaire ouvert à la place de la page : « Retour » le referme.
    if (backClosesScreen()) return window.history.back();
    void canLeave().then((leave) => leave && goBack());
  };
}
