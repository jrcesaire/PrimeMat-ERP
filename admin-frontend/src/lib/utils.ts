/**
 * Utilitaires transverses.
 */
import { clsx, type ClassValue } from "clsx";
import { extendTailwindMerge } from "tailwind-merge";

/**
 * Sans cette déclaration, `text-body`, `text-micro`… passent pour des couleurs :
 * la fusion supprimait alors la taille, ou la couleur du texte des boutons.
 */
const twMerge = extendTailwindMerge({
  extend: {
    classGroups: {
      "font-size": [
        { text: ["micro", "tiny", "small", "body", "title", "heading", "page", "metric"] },
      ],
    },
  },
});

/** Fusionne des classes Tailwind en résolvant les conflits. */
export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

/**
 * Deux chemins désignent-ils la même entrée de navigation ?
 *
 * Comparaison **exacte** sur le segment : `/console/etablissements` ne doit pas
 * allumer « Utilisateurs », et `/console` (accueil) ne doit pas rester allumé
 * sur toutes les sous-pages. Le slash final est ignoré.
 */
export function isSamePath(pathname: string | null | undefined, href: string): boolean {
  const clean = (value: string) => value.replace(/\/+$/, "") || "/";
  return clean(pathname ?? "") === clean(href);
}

/** Premier segment utile d'un chemin (`/console/roles/12` → `roles`). */
export function secondSegment(pathname: string | null | undefined): string {
  const parts = (pathname ?? "").split("/").filter(Boolean);
  return parts[1] ?? "";
}
