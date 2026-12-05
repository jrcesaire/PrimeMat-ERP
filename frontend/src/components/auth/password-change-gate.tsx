/**
 * Garde global : mot de passe provisoire ⇒ écran de changement, partout.
 *
 * Pourquoi un garde **monté dans le layout racine** plutôt qu'une vérification
 * page par page : l'ERP n'a aucun garde d'authentification dans ses layouts, et
 * une trentaine d'écrans métier existent. Un utilisateur créé par un
 * administrateur arrive avec un mot de passe généré ; sans ce garde il verrait
 * un tableau de bord vide, une liste en erreur ou un `403` brut avant d'être
 * renvoyé — quand il serait renvoyé. Ici, le renvoi est immédiat, quel que soit
 * l'écran d'entrée (lien direct, favori, retour arrière).
 *
 * Le serveur reste l'arbitre : ce composant ne fait que refléter une contrainte
 * qu'il applique déjà (`403 password_change_required`).
 */
"use client";

import { useEffect } from "react";
import { usePathname, useRouter } from "next/navigation";

import { useCurrentUser } from "@/hooks/useAuth";
import { PASSWORD_CHANGE_PATH, shouldForcePasswordChange } from "@/lib/auth/password";

export function PasswordChangeGate() {
  const pathname = usePathname();
  const router = useRouter();
  const { data: user } = useCurrentUser();

  const forced = shouldForcePasswordChange(user, pathname);

  useEffect(() => {
    if (forced) {
      // `replace` : l'écran métier ne doit pas rester dans l'historique, sinon
      // le bouton « précédent » ramène sur une page fermée par le serveur.
      router.replace(PASSWORD_CHANGE_PATH);
    }
  }, [forced, router]);

  return null;
}
