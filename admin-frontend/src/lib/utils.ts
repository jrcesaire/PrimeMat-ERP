/**
 * Utilitaires transverses.
 */
import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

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
