/**
 * Racine de la console : aucune page d'accueil propre, tout passe par
 * `/console`. La redirection est faite côté serveur (aucun écran vide).
 */
import { redirect } from "next/navigation";

import { CONSOLE_HOME } from "@/lib/nav";

export default function RootPage() {
  redirect(CONSOLE_HOME);
}
