/**
 * En-tête de la console.
 *
 * Trois informations, pas quatre : l'établissement administré (toujours
 * visible — on ne doit jamais oublier sur quel site on agit), le profil connecté
 * et son rôle. Le lien de changement d'établissement n'apparaît qu'en présence
 * de plusieurs sites.
 */
"use client";

import Link from "next/link";
import { Building2, UserRound } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import type { CurrentUser } from "@/lib/types";

function roleLabel(user: CurrentUser): string {
  if (user.is_superuser) return "Superadministrateur";
  const first = user.roles?.[0];
  return first?.name ?? "—";
}

export function ConsoleHeader({ user }: { user: CurrentUser }) {
  const agency = user.agency;
  const canSwitch = (user.agencies?.length ?? 0) > 1;

  return (
    <header className="flex h-14 shrink-0 items-center justify-between gap-4 border-b border-line bg-surface px-5">
      <div className="flex min-w-0 items-center gap-2">
        <Building2 className="h-4 w-4 shrink-0 text-muted" aria-hidden="true" />
        <span className="truncate text-body font-medium text-ink">
          {agency?.name ?? "Tous les établissements"}
        </span>
        {agency?.short_code && (
          <Badge variant="secondary" className="tabular">
            {agency.short_code}
          </Badge>
        )}
        {canSwitch && (
          <Link
            href="/select-agency"
            className="rounded-control text-small font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]"
          >
            Changer
          </Link>
        )}
      </div>

      <div className="flex min-w-0 items-center gap-2">
        <UserRound className="h-4 w-4 shrink-0 text-muted" aria-hidden="true" />
        <span className="truncate text-body text-ink">
          {user.first_name} {user.last_name}
        </span>
        <Badge variant="outline" className="hidden shrink-0 sm:inline-flex">
          {roleLabel(user)}
        </Badge>
      </div>
    </header>
  );
}
