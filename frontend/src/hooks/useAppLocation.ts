/**
 * Emplacement courant (page et module), et titre de l'onglet du navigateur.
 *
 * Partagé par les en-têtes des deux affichages, pour qu'ils nomment toujours
 * l'écran de la même façon.
 */
"use client";

import { useEffect, useMemo } from "react";
import { usePathname } from "next/navigation";

import { useCurrentCompany } from "@/hooks/useAuth";
import { currentLocation, type AppLocation } from "@/lib/nav-config";

export function useAppLocation(fallback?: string): AppLocation {
  const pathname = usePathname();
  const { data: company } = useCurrentCompany();
  const location = useMemo(
    () => currentLocation(pathname, fallback),
    [pathname, fallback],
  );

  useEffect(() => {
    const parts = [location.page, location.module, company?.name ?? "GEA ERP"];
    document.title = parts.filter(Boolean).join(" · ");
  }, [location, company?.name]);

  return location;
}
