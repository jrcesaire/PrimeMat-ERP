/**
 * Ouverture d'un formulaire d'ajout, par bouton ou par adresse.
 *
 * `/console/roles/new` affiche la liste des rôles avec sa fenêtre de création
 * ouverte : les liens directs restent valables. La refermer ramène à la liste.
 */
"use client";

import { useState } from "react";
import { usePathname, useRouter } from "next/navigation";

export function useNewForm(listPath: string) {
  const router = useRouter();
  const onNewRoute = usePathname().replace(/\/$/, "").endsWith("/new");
  const [open, setOpen] = useState(onNewRoute);

  const close = () => {
    setOpen(false);
    if (onNewRoute) router.replace(listPath);
  };

  return { open, show: () => setOpen(true), close };
}
