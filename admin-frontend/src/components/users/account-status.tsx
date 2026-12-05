/**
 * Pastilles d'état d'un compte.
 *
 * Trois informations distinctes, jamais fusionnées : le compte est-il actif, est-il
 * superadministrateur, doit-il encore changer son mot de passe. Les mélanger
 * ferait perdre l'information la plus actionnable.
 */
import { Badge } from "@/components/ui/badge";
import type { UserAdmin } from "@/lib/types";

export function AccountStatusBadges({ user }: { user: UserAdmin }) {
  return (
    <span className="flex flex-wrap items-center gap-1.5">
      {user.is_active ? (
        <Badge variant="success">Actif</Badge>
      ) : (
        <Badge variant="destructive">Suspendu</Badge>
      )}
      {user.is_superuser && <Badge variant="info">Superadmin</Badge>}
      {user.must_change_password && (
        <Badge variant="warning" title="Le mot de passe initial n'a pas encore été changé">
          Mot de passe à changer
        </Badge>
      )}
    </span>
  );
}
