/**
 * Ouverture d'un formulaire d'ajout, par bouton ou par adresse.
 *
 * `/dashboard/expenses/new` affiche la liste des dépenses avec son formulaire
 * d'ajout ouvert : menus, raccourcis et liens directs restent valables. Le
 * refermer ramène à l'adresse de la liste.
 */
"use client";

import { useState } from "react";
import { usePathname, useRouter } from "next/navigation";

import { lastRouteSegment } from "@/lib/utils";

export function useNewForm(listPath: string) {
  const router = useRouter();
  const onNewRoute = lastRouteSegment(usePathname()) === "new";
  const [open, setOpen] = useState(onNewRoute);

  const onOpenChange = (next: boolean) => {
    setOpen(next);
    if (!next && onNewRoute) router.replace(listPath);
  };

  return { open, onOpenChange, routed: onNewRoute };
}
