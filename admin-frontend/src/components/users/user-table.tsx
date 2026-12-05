/**
 * Tableau des comptes.
 *
 * Tableau HTML réel (`<table>`, `<th scope="col">`) : un lecteur d'écran annonce
 * les en-têtes avec chaque cellule. Les dates passent par `formatRelative`, les
 * nombres par `Intl`, jamais de format en dur.
 */
"use client";

import Link from "next/link";

import { formatRelative } from "@/lib/format";
import type { UserAdmin } from "@/lib/types";
import { displayName, initials } from "@/lib/users";

import { AccountStatusBadges } from "./account-status";

export function UserTable({ users }: { users: UserAdmin[] }) {
  return (
    <div className="relative overflow-x-auto rounded-card border border-line bg-surface">
      <table className="w-full border-collapse text-left">
        <caption className="sr-only">
          Comptes de l&apos;entreprise, avec leurs rôles, leurs établissements et
          leur statut
        </caption>
        <thead>
          <tr className="border-b border-line">
            <th scope="col" className="px-4 py-2.5 text-micro font-semibold uppercase tracking-wide text-faint">
              Compte
            </th>
            <th scope="col" className="px-4 py-2.5 text-micro font-semibold uppercase tracking-wide text-faint">
              Rôles
            </th>
            <th scope="col" className="px-4 py-2.5 text-micro font-semibold uppercase tracking-wide text-faint">
              Établissements
            </th>
            <th scope="col" className="px-4 py-2.5 text-micro font-semibold uppercase tracking-wide text-faint">
              Statut
            </th>
            <th scope="col" className="px-4 py-2.5 text-micro font-semibold uppercase tracking-wide text-faint">
              Dernière connexion
            </th>
            <th scope="col" className="px-4 py-2.5">
              <span className="sr-only">Actions</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {users.map((user) => (
            <tr key={user.id} className="border-b border-line last:border-0 hover:bg-subtle">
              <td className="px-4 py-2.5">
                <div className="flex items-center gap-2.5">
                  <span
                    aria-hidden="true"
                    className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-neutral-soft text-tiny font-semibold text-muted"
                  >
                    {initials(user.first_name, user.last_name)}
                  </span>
                  <span className="min-w-0">
                    <span className="block truncate text-body font-medium text-ink">
                      {displayName(user.first_name, user.last_name)}
                    </span>
                    <span className="block truncate text-small text-muted">
                      {user.email}
                    </span>
                  </span>
                </div>
              </td>
              <td className="px-4 py-2.5">
                {user.roles.length === 0 ? (
                  <span className="text-small text-warning">Aucun rôle</span>
                ) : (
                  <span className="flex flex-wrap gap-1">
                    {user.roles.map((role) => (
                      <span
                        key={role.id}
                        className="rounded-chip border border-line px-1.5 py-0.5 text-tiny text-muted"
                        title={role.code}
                      >
                        {role.name}
                      </span>
                    ))}
                  </span>
                )}
              </td>
              <td className="px-4 py-2.5 text-small text-muted">
                {user.agency_name ?? (
                  <span className="text-faint">Aucun</span>
                )}
                {user.agency_ids.length > 1 && (
                  <span className="ml-1 text-faint tabular">
                    +{user.agency_ids.length - 1}
                  </span>
                )}
              </td>
              <td className="px-4 py-2.5">
                <AccountStatusBadges user={user} />
              </td>
              <td className="px-4 py-2.5 text-small text-muted">
                {user.last_login_at ? (
                  <span title={user.last_login_at}>
                    {formatRelative(user.last_login_at)}
                  </span>
                ) : (
                  <span className="text-faint">Jamais</span>
                )}
              </td>
              <td className="px-4 py-2.5 text-right">
                <Link
                  href={`/console/utilisateurs/${user.id}`}
                  className="rounded-control text-small font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--btn-ring)]"
                >
                  Gérer
                  <span className="sr-only"> {displayName(user.first_name, user.last_name)}</span>
                </Link>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
